#!/usr/bin/env python3
"""Turn a real textbook chapter into a draft Saral Seekh content pack with GenAI.

    .venv/bin/python tools/generate_pack.py --id class7-science-nutrition-in-plants-hi \\
        --en ncert_class7_sci_ch1_en.pdf --hi ncert_class7_vigyan_ch1_hi.pdf \\
        --grade 7 --subject विज्ञान

Pipeline (each step is reported in review/<id>/report.md):
  1. Extract   chapter text from PDF (PyMuPDF) or .txt/.md; --ocr uses Tesseract (hin+eng)
               for scanned books or PDFs whose Hindi font extracts as garbage.
  2. Generate  Claude Opus 5.5 writes the pack as schema-constrained JSON: three reading levels
               (english / original Hindi / easy Hindi), worked examples, glossary, quiz.
               Levels you give a source for (--en, --hi) are copied from it, not rewritten.
  3. Check     local checks: source levels really match the source, easy-Hindi sentence length,
               quiz answer spread.
  4. Fact check Claude Haiku 5.5 checks every generated sentence, quiz answer and glossary entry
               against the source text and flags anything unsupported.
  5. Back-translate (optional, --backtranslate) AI4Bharat IndicTrans2 hi→en + chrF vs the
               English source, to flag lost meaning. Needs requirements-genai.txt.
  6. Write     packs/<id>/pack.json with review.status = "pending", then validate it with
               build_pack. make_qr.py refuses pending packs until a teacher runs
               tools/approve_pack.py.

Credentials: --provider anthropic uses the SDK's default chain (`ant auth login`, or
ANTHROPIC_API_KEY). --provider bedrock (bedrock-runtime, global inference profiles) or
bedrock-mantle uses the default AWS credential chain (AWS_PROFILE) and AWS_REGION.
Nothing is stored. The source text is sent to the model provider; only use public textbook content.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import difflib
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKS, REVIEW = ROOT / "packs", ROOT / "review"
sys.path.insert(0, str(Path(__file__).resolve().parent))

LEVELS = [
    {"id": "english", "label": "English (original)", "lang": "en-IN"},
    {"id": "original", "label": "हिंदी (पाठ्यपुस्तक)", "lang": "hi-IN"},
    {"id": "simple", "label": "आसान हिंदी", "lang": "hi-IN"},
]
LEVEL_IDS = [lvl["id"] for lvl in LEVELS]
# Every level says where its text comes from: "textbook" (copied from the book), "translation" (translated by
# AI from the other book) or "simplified" (rewritten in easy words by AI). The app shows it with the level.
LEVEL_LABELS = {
    ("english", "textbook"): "English — textbook", ("english", "translation"): "English — AI translation",
    ("original", "textbook"): "हिंदी — पाठ्यपुस्तक", ("original", "translation"): "हिंदी — AI अनुवाद",
    ("simple", "simplified"): "आसान हिंदी — AI सरल रूप",
}


SUBJECT_EN = {"विज्ञान": "Science", "विद्युत अभियांत्रिकी": "Electrical Engineering",
              "यांत्रिक अभियांत्रिकी": "Mechanical Engineering", "सिविल अभियांत्रिकी": "Civil Engineering", "गणित": "Mathematics", "अंग्रेज़ी": "English", "अंग्रेजी": "English",
              "हिंदी": "Hindi", "सामाजिक विज्ञान": "Social Science", "पर्यावरण अध्ययन": "Environmental Studies"}


def levels_for(copied):
    """The pack's levels, labelled by source. copied = level ids whose text was copied from a textbook."""
    out = []
    for lvl in LEVELS:
        src = "simplified" if lvl["id"] == "simple" else ("textbook" if lvl["id"] in copied else "translation")
        out.append({**lvl, "label": LEVEL_LABELS[(lvl["id"], src)], "source": src})
    return out
MODELS = {
    "anthropic": {"gen": "claude-opus-5-5", "check": "claude-haiku-5-5"},
    # bedrock-runtime (InvokeModel) with cross-region inference profiles
    "bedrock": {"gen": "global.anthropic.claude-opus-5-5", "check": "global.anthropic.claude-haiku-5-5"},
    # Bedrock's Messages-API endpoint (Mantle), where the account has it
    "bedrock-mantle": {"gen": "anthropic.claude-opus-5-5", "check": "anthropic.claude-haiku-5-5"},
}
EASY_MAX_WORDS = 15  # flag easy-Hindi sentences longer than this

# ---------------------------------------------------------------- schemas
_S = {"type": "string"}
_LV = {"type": "object", "properties": {k: _S for k in LEVEL_IDS},
       "required": LEVEL_IDS, "additionalProperties": False}
PACK_SCHEMA = {
    "type": "object",
    "properties": {
        "title": _LV,
        "sections": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": _S, "heading": _LV, "text": _LV, "example": _LV},
            "required": ["id", "heading", "text", "example"], "additionalProperties": False}},
        "glossary": {"type": "array", "items": {
            "type": "object", "properties": {"term": _S, "meaning": _S},
            "required": ["term", "meaning"], "additionalProperties": False}},
        "quiz": {"type": "array", "items": {
            "type": "object",
            "properties": {"section_id": _S, "question": _S, "options": {"type": "array", "items": _S},
                           "answer": {"type": "integer"}, "explanation": _S},
            "required": ["section_id", "question", "options", "answer", "explanation"],
            "additionalProperties": False}},
        "formulas": {"type": "array", "items": {
            "type": "object", "properties": {"id": _S, "mathml": _S, "speech": _LV},
            "required": ["id", "mathml", "speech"], "additionalProperties": False}},
    },
    "required": ["title", "sections", "glossary", "quiz", "formulas"], "additionalProperties": False,
}
CHECK_SCHEMA = {
    "type": "object",
    "properties": {"claims": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "where": _S, "text": _S,
            "verdict": {"type": "string", "enum": ["supported", "not_in_source", "contradicts_source"]},
            "note": _S},
        "required": ["where", "text", "verdict", "note"], "additionalProperties": False}}},
    "required": ["claims"], "additionalProperties": False,
}

GEN_SYSTEM = """You turn one real school textbook chapter into a study pack for Hindi-medium students in \
India. The request gives the class and subject; write for that age. Many are first-generation learners who \
read below grade level and study alone on a shared phone. A teacher reviews your output before students see it.

For a language lesson (e.g. an English poem or story), the "english" level is the lesson text itself, kept \
line by line, and the Hindi levels tell the child what it means so they can understand and enjoy the \
English. Teaching points in the lesson (new words, sounds such as "a" / "an") become sections, examples \
or quiz questions in their own right. Quiz questions may quote English words from the lesson.

Write every section at three reading levels:
- "english": the chapter's own English text for that section.
- "original": the chapter's textbook-level Hindi (formal, as in the NCERT Hindi edition).
- "simple" (आसान हिंदी): the same ideas for a weak reader.
  * Short sentences: one idea each, at most 12 words where possible.
  * Everyday spoken Hindi words (खाना, पानी, हवा, धूप) instead of Sanskritised ones; when a scientific \
term matters for exams, keep it and explain it right away, e.g. "इसे प्रकाश संश्लेषण कहते हैं".
  * Keep every fact, number and cause-effect link from the source. Do not add facts that are not in \
the source. An everyday comparison ("पत्ती पौधे की रसोई है") is fine if it adds no new claim.
  * Devanagari script. Use "\\n" between paragraphs.

Rules for levels marked COPY in the request: copy the source text for that section exactly (fix only \
broken line wraps, hyphenation and OCR noise). Leave out page headers, page numbers, \
"Reprint" lines, "Note to the teacher" boxes, drawing activities and exercises at the end, unless they \
explain a concept.

Sections: follow the chapter's own headings, 3-12 sections, ids "s1", "s2", ... in order. Each "heading" \
is short. "example": a worked example or formula box for that section at all three levels (e.g. \
"हवा + पानी + धूप → खाना + ऑक्सीजन"); use empty strings for all three when the section has none.

Glossary: 6-15 hard words from the chapter. "term" is the Hindi textbook word (English word in brackets \
if useful), "meaning" is a one-line explanation in easy Hindi.

Quiz: 6-10 multiple-choice questions in easy Hindi, covering the main ideas across sections, testing \
understanding rather than word-matching. Exactly 4 options each, one correct, plausible distractors, \
correct option at varied positions. "answer" is the 0-based index of the correct option. \
"explanation" says in one or two easy Hindi sentences why it is correct. "section_id" names the section \
the question tests. Every quiz fact must come from the source.

"title": the chapter title at all three levels."""

# Formulas and other technical notation, for every book (appended to GEN_SYSTEM).
FORMULA_RULES = """

Formulas and technical notation. Whenever the source has an equation, formula, chemical equation or any \
expression with fractions, powers, roots, subscripts, Greek letters, integrals, derivatives, vectors or \
matrices, do NOT type it as plain text. Put a placeholder where it belongs, written as two braces, "f:", the id, two braces: {{f:f1}}, \
{{f:f2}}, ... (ids f1, f2, ... in order of first use; reuse the same id for the same formula; the same placeholder can appear at all three levels, \
in examples, in the glossary and in quiz questions and options), and define it once in "formulas":
- "mathml": presentation MathML, exactly one <math> element (add display="block" when it stands on its own \
line), using only these elements: math, mrow, mi, mn, mo, mtext, mspace, mfrac, msqrt, mroot, msub, msup, \
msubsup, munder, mover, munderover, mtable, mtr, mtd, mstyle, mpadded, mphantom. No other elements, no \
attributes other than display, mathvariant, stretchy, fence, separator, lspace, rspace, linethickness, \
columnalign, displaystyle, scriptlevel. Copy the formula exactly as printed, with its symbols and units.
- "speech": how it is read aloud at each level, in that level's language, as a teacher would say it: \
english "v equals R times i", "i equals d q by d t"; Hindi levels "v बराबर R गुणा i", "i बराबर dq बटा dt". \
Say letters by name, say what each operator does, no colons or brackets.
Keep short quantities with units (220 V, 50 Hz, 2 Ω, 25 °C) and single symbols as plain text. An empty \
"formulas" list is right for a chapter without formulas.
Tables: write the values of a table of data in the text as short sentences or "a: b" lists; never drop values.
Page images: when page images are given, they are the real pages. Read formulas, tables and labels from \
them wherever the extracted text is broken (extracted formulas often come out one symbol per line)."""

# Added to GEN_SYSTEM for --audience diploma (AICTE polytechnic diploma textbooks). It overrides the school rules.
DIPLOMA_RULES = """

THIS CHAPTER IS FROM A POLYTECHNIC DIPLOMA ENGINEERING TEXTBOOK, not a school book. The readers are \
Hindi-medium diploma students (about 16-19 years old), many from rural Hindi-medium schools, who find the \
English technical book hard. These rules replace the school-specific ones above where they differ:
- Technical terms: in both Hindi levels, give the English term in brackets the first time it appears in a \
section, e.g. "प्रतिरोध (resistance)", because exams, data sheets and workplaces use the English terms.
- Keep every formula, symbol, SI unit and number exactly (V = I × R, 220 V, 50 Hz). Write formulas in plain \
text with × and ÷, not LaTeX. Never round or change a value.
- "example": put a worked numerical or a formula box here when the section has one, step by step, with units \
at every step.
- "simple" level: short sentences (at most 15 words), everyday Hindi for the explanation, but technical \
terms stay (with the English in brackets). A comparison from daily life (पानी की पाइप जैसे करंट) is fine \
if it adds no new claim.
- Quiz: about a third may be one-step numericals with units; the rest test understanding. Options in a \
numerical differ by realistic mistakes (wrong unit, forgot a factor), not by random numbers.
- Glossary: the English technical term with its Hindi word and a one-line easy-Hindi meaning."""

CHECK_SYSTEM = """You are a careful fact checker for a school study pack. The SOURCE below is the real \
textbook chapter. You will be given generated material for one part of the pack. For every sentence of \
the generated text (both Hindi levels and the example), every quiz question with its marked answer and \
explanation, and every glossary entry you are given, decide:
- "supported": the source states it, or it is a faithful simplification/translation of the source. \
Rephrasing, everyday comparisons and explanations of a term that add no new factual claim count as supported. \
So do translations of the source's words and sentences, and the plain dictionary meaning of a word that \
appears in the source (e.g. "rat – चूहा", "tricycle – तीन पहियों वाली साइकिल"): the student needs those \
to understand the lesson. Flag the meaning only if it is wrong for how the source uses the word.
- "not_in_source": it makes a factual claim the source does not make (even if true in general).
- "contradicts_source": it conflicts with the source, or the marked quiz answer is wrong.
For quiz questions, check the question, the marked answer and the explanation. The other options are \
meant to be wrong: do not list them, and flag one only if it is ALSO correct per the source (two right answers).
Formulas appear as {{f:ID}} placeholders; their MathML and read-aloud text are listed under "formulas". \
Check every formula against the source and the page images (if given): a wrong symbol, sign, power, value or \
unit, or a read-aloud text that says something different from the MathML, is "contradicts_source" \
(where = "formula f3"). Page images show the real pages; the extracted text may have broken formulas.
List each item once. "where" is e.g. "original", "simple", "example", "quiz q3", "glossary". \
"text" is the sentence or item, copied. "note" is a short English reason (empty when supported).

SOURCE:
"""

# ---------------------------------------------------------------- extract
DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def parse_pages(spec, n):
    if not spec:
        return list(range(n))
    pages = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        pages.extend(range(int(a) - 1, int(b or a)))
    bad = [p + 1 for p in pages if not 0 <= p < n]
    if bad:
        sys.exit(f"pages out of range (PDF has {n}): {bad}")
    return pages


def extract(path: Path, pages=None, ocr=False) -> str:
    if path.suffix.lower() in (".txt", ".md"):
        return path.read_text(encoding="utf-8")
    if path.suffix.lower() != ".pdf":
        sys.exit(f"{path}: use a .pdf, .txt or .md file")
    try:
        import pymupdf as fitz
    except ImportError:
        sys.exit("missing dependency: .venv/bin/pip install -r requirements.txt")
    out = []
    with fitz.open(path) as doc:
        for i in parse_pages(pages, doc.page_count):
            page = doc[i]
            if ocr:
                try:
                    import pytesseract
                    from PIL import Image
                except ImportError:
                    sys.exit("--ocr needs: pip install -r requirements-genai.txt, plus the tesseract binary "
                             "with Hindi data (e.g. tesseract-langpack-hin)")
                pix = page.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                txt = pytesseract.image_to_string(img, lang="hin+eng")
            else:
                txt = page.get_text()
            out.append(f"[page {i + 1}]\n{txt.strip()}")
    return "\n\n".join(out)


def devanagari_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum(bool(DEVANAGARI.match(c)) for c in letters) / max(1, len(letters))


# Some NCERT Hindi PDFs (e.g. the 2024+ "Jigyasa" books) extract with font artefacts: vowel signs and
# halants repeated (मेंंं, सूर््य), letters repeated (ततथा), stray symbols after ि (वृद्धििĦ), and
# zero-width joiners / hair spaces inside words. These rules undo them; they only run when the
# artefacts are frequent, so clean text is left alone.
_MARKS = "\u0901-\u0903\u093c\u093e-\u094d\u0962\u0963"
_REPEAT_MARK = re.compile(f"([{_MARKS}])\\1+")
_REPEAT_CONS = re.compile("([\u0915-\u0939\u0958-\u095f])\\1+(?!\u094d)")
_JUNK = re.compile("(?<=[\u0900-\u097f])[\ufffd\u0080-\u00ff\u0100-\u024f\u200b-\u200d\u200a\u2060]+"
                   "|[\u200b-\u200d\u200a\u2060\ufffd]")


def hindi_garble_score(text: str) -> float:
    """Repeated vowel signs / halants per Devanagari character (clean Hindi is ~0)."""
    dev = len(DEVANAGARI.findall(text))
    return len(_REPEAT_MARK.findall(text)) / max(1, dev)


def clean_hindi(text: str) -> str:
    text = text.replace("\x99", "•").replace("\u2009", " ").replace("\xa0", " ")
    text = _JUNK.sub("", text)
    text = re.sub("(?<=[\u0900-\u097f])[A-Za-z](?=[\u0900-\u097f])", "", text)  # stray Latin glyph inside a word
    text = _REPEAT_MARK.sub(r"\1", text)
    text = _REPEAT_CONS.sub(r"\1", text)
    return unicodedata.normalize("NFC", text)


# ---------------------------------------------------------------- model calls
def make_client(provider: str, region=None):
    try:
        import anthropic
    except ImportError:
        sys.exit("missing dependency: .venv/bin/pip install -r requirements.txt")
    if provider.startswith("bedrock"):
        region = region or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
        if not region:
            sys.exit(f"--provider {provider} needs --region or AWS_REGION")
        if provider == "bedrock-mantle":
            return anthropic.AnthropicBedrockMantle(aws_region=region)
        return anthropic.AnthropicBedrock(aws_region=region)
    return anthropic.Anthropic()


def message_json(msg, what):
    if msg.stop_reason == "refusal":
        cat = getattr(getattr(msg, "stop_details", None), "category", None)
        raise RuntimeError(f"{what}: the model declined (category {cat}); check the source text")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError(f"{what}: output hit max_tokens; split the chapter with --pages and run per part")
    text = next((b.text for b in msg.content if b.type == "text"), None)
    if text is None:
        raise RuntimeError(f"{what}: no text in the response (stop_reason {msg.stop_reason})")
    return json.loads(text)


def math_garble_score(text: str) -> float:
    """Share of text lines that are one or two characters long: what extracted formulas look like."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("[page ")]
    return sum(len(ln) <= 2 for ln in lines) / max(1, len(lines))


def page_images(path: Path, pages=None, width=1100):
    """The chosen PDF pages as JPEG image blocks for the model (it reads formulas, tables and labels from them)."""
    import base64
    import pymupdf
    out = []
    with pymupdf.open(path) as doc:
        for i in parse_pages(pages, doc.page_count):
            page = doc[i]
            zoom = width / page.rect.width
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            out.append({"type": "text", "text": f"Page {i + 1} of {path.name}:"})
            out.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode(pix.tobytes("jpeg", jpg_quality=75)).decode()}})
    return out


def generate(client, provider, model, sources: dict, meta: dict, images=None) -> dict:
    diploma = meta.get("audience") == "diploma"
    parts = [f"Chapter for polytechnic diploma, semester {meta['grade']}, {meta['subject']}." if diploma
             else f"Chapter for Class {meta['grade']} {meta['subject']}."]
    for lvl in LEVEL_IDS:
        if lvl in sources:
            parts.append(f'Level "{lvl}": COPY from the source text below.')
        elif lvl != "simple":
            parts.append(f'Level "{lvl}": no source given; translate faithfully from the other source.')
    for lvl, text in sources.items():
        parts.append(f'<source level="{lvl}">\n{text}\n</source>')
    kwargs = dict(
        model=model, max_tokens=128000, system=GEN_SYSTEM + FORMULA_RULES + (DIPLOMA_RULES if diploma else ""),  # max_tokens: model maximum
        messages=[{"role": "user", "content": [{"type": "text", "text": "\n\n".join(parts)}] + list(images or [])}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": PACK_SCHEMA}},
    )
    if provider == "anthropic":  # server-side refusal fallback (Claude API only)
        ctx = client.beta.messages.stream(**kwargs, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    else:
        ctx = client.messages.stream(**kwargs)
    with ctx as stream:
        msg = stream.get_final_message()
    return message_json(msg, "generation")


def check_units(draft: dict):
    """One fact-check request per section (with its quiz items), plus one for the glossary."""
    quiz_by_sec = {}
    for i, q in enumerate(draft["quiz"]):
        quiz_by_sec.setdefault(q["section_id"], []).append((i, q))
    known = {s["id"] for s in draft["sections"]}
    units = []
    for s in draft["sections"]:
        body = {"original": s["text"]["original"], "simple": s["text"]["simple"]}
        if s["example"]["original"].strip():
            body["example"] = s["example"]["original"] + " | " + s["example"]["simple"]
        qs = quiz_by_sec.get(s["id"], [])
        if s is draft["sections"][-1]:  # quiz items naming an unknown section go with the last one
            qs += [iq for sid, lst in quiz_by_sec.items() if sid not in known for iq in lst]
        body["quiz"] = [{"id": f"q{i + 1}", "question": q["question"], "options": q["options"],
                         "marked_answer": q["options"][q["answer"]] if 0 <= q["answer"] < len(q["options"]) else None,
                         "explanation": q["explanation"]} for i, q in qs]
        used = sorted(set(FORMULA_REF.findall(json.dumps(body, ensure_ascii=False))))
        if used:
            fm = {f["id"]: f for f in draft.get("formulas", [])}
            body["formulas"] = [{"id": i, "mathml": fm[i]["mathml"], "read_aloud": fm[i]["speech"]} for i in used if i in fm]
        units.append((s["id"], body))
    units.append(("glossary", {"glossary": draft["glossary"]}))
    return units


FORMULA_REF = re.compile(r"\{\{f:([A-Za-z0-9_-]+)\}\}")


def fact_check(client, model, source_text: str, draft: dict, workers=4, images=None) -> list:
    system = [{"type": "text", "text": CHECK_SYSTEM + source_text, "cache_control": {"type": "ephemeral"}}]
    pages = [dict(b) for b in (images or [])]
    if pages:  # the page images are part of the cached prefix too
        pages[-1]["cache_control"] = {"type": "ephemeral"}

    def run(unit):
        name, body = unit
        msg = client.messages.create(
            model=model, max_tokens=16000, system=system,
            messages=[{"role": "user", "content": pages + [{"type": "text", "text": "Generated material to check:\n"
                       + json.dumps(body, ensure_ascii=False, indent=1)}]}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": CHECK_SCHEMA}},
        )
        return [dict(c, unit=name) for c in message_json(msg, f"fact check {name}")["claims"]]

    units = check_units(draft)
    # first call alone so the cached source is written once, then the rest in parallel
    claims = run(units[0])
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(run, units[1:]):
            claims.extend(res)
    return claims


# ---------------------------------------------------------------- local checks
SENT_SPLIT = re.compile(r"(?<=[।.?!])\s+|\n+")


def sentences(text: str):
    return [s.strip() for s in SENT_SPLIT.split(text or "") if s.strip()]


def norm(text: str) -> str:
    """Lower case, NFC, and every run of characters that isn't a letter, digit or combining mark (Hindi matras are
    marks) turned into one space."""
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"\s+", " ", "".join(c if unicodedata.category(c)[0] in "LNM" else " " for c in text)).strip()


def _near_copy(s: str, src: str) -> bool:
    """True if sentence s (normalized) appears in src (normalized) word for word, allowing small differences.

    s is compared with short stretches of src only, found through word runs the two share: compared with a whole
    chapter, scattered single letters add up and any sentence would look copied. A sentence split by the page layout
    (two columns, a box in between) counts when its pieces, each at least 8 characters, are found in several places."""
    if s in src:
        return True
    words = s.split()
    n = min(3, len(words))
    offsets, at = [], 0  # character offset of each word in s
    for w in words:
        offsets.append(s.index(w, at))
        at = offsets[-1] + len(w)
    starts = Counter()
    for i in range(len(words) - n + 1):
        gram = " ".join(words[i:i + n])
        k = src.find(gram)
        while k != -1:
            starts[(k - offsets[i]) // 8] += 1  # where s would start in src, in steps of 8 characters
            k = src.find(gram, k + 1)
    pad = max(8, len(s) // 10)
    covered = bytearray(len(s))
    for start, _ in starts.most_common(12):
        lo = max(0, start * 8 - pad)
        window = src[lo:start * 8 + len(s) + 2 * pad]
        blocks = difflib.SequenceMatcher(None, s, window, autojunk=False).get_matching_blocks()
        if sum(b.size for b in blocks) / len(s) >= 0.9:
            return True
        for b in blocks:
            if b.size >= 8:
                covered[b.a:b.a + b.size] = b"\x01" * b.size
    return sum(covered) / len(s) >= 0.9


def source_match(generated: str, source: str) -> float:
    """Share of generated sentences that appear (near-)verbatim in the source."""
    src = norm(source)
    sents = [norm(s) for s in sentences(generated)]
    sents = [s for s in sents if len(s) > 8]
    if not sents:
        return 1.0
    return sum(_near_copy(s, src) for s in sents) / len(sents)


def fix_formula_refs(draft: dict) -> int:
    """{{f1}} (a common slip) → {{f:f1}} for every defined formula id, in a draft or a pack. Returns how many."""
    fm = draft.get("formulas") or []
    ids = set(fm) if isinstance(fm, dict) else {f["id"] for f in fm}
    if not ids:
        return 0
    slip = re.compile(r"\{\{(" + "|".join(map(re.escape, sorted(ids, key=len, reverse=True))) + r")\}\}")
    n = 0

    def walk(x):
        nonlocal n
        if isinstance(x, str):
            y, k = slip.subn(r"{{f:\1}}", x)
            n += k
            return y
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: (v if k == "formulas" else walk(v)) for k, v in x.items()}
        return x
    draft.update(walk(draft))
    return n


def formula_problems(draft: dict) -> list:
    """Every {{f:id}} defined, every definition valid MathML (allowed elements only) and readable aloud."""
    from build_pack import mathml_problem
    probs = []
    defined = {}
    for f in draft.get("formulas", []):
        if f["id"] in defined:
            probs.append(f"formula {f['id']} defined twice")
        defined[f["id"]] = f
        if (err := mathml_problem(f["mathml"])):
            probs.append(f"formula {f['id']}: {err}")
        missing = [k for k in LEVEL_IDS if not f["speech"].get(k, "").strip()]
        if missing:
            probs.append(f"formula {f['id']}: no read-aloud text for {missing}")
    rest = json.dumps({k: v for k, v in draft.items() if k != "formulas"}, ensure_ascii=False)
    used = set(FORMULA_REF.findall(rest))
    for odd in sorted(set(re.findall(r"\{\{[^}]*\}\}", rest)) - {f"{{{{f:{i}}}}}" for i in used}):
        probs.append(f"{odd} is not a formula placeholder")
    for fid in sorted(used - set(defined)):
        probs.append(f"{{{{f:{fid}}}}} is used but not defined")
    for fid in sorted(set(defined) - used):
        probs.append(f"formula {fid} is defined but never used")
    return probs


def local_checks(draft: dict, sources: dict) -> dict:
    out = {"source_match": {}, "long_easy_sentences": [], "easy_avg_words": 0.0, "problems": []}
    for lvl, src in sources.items():
        out["source_match"][lvl] = {s["id"]: round(source_match(s["text"][lvl], src), 2) for s in draft["sections"]}
    words = []
    for s in draft["sections"]:
        for sent in sentences(s["text"]["simple"]):
            n = len(sent.split())
            words.append(n)
            if n > EASY_MAX_WORDS:
                out["long_easy_sentences"].append({"section": s["id"], "words": n, "text": sent})
    out["easy_avg_words"] = round(sum(words) / max(1, len(words)), 1)
    ids = [s["id"] for s in draft["sections"]]
    if len(set(ids)) != len(ids):
        out["problems"].append("duplicate section ids")
    for i, q in enumerate(draft["quiz"]):
        if len(q["options"]) != 4:
            out["problems"].append(f"q{i + 1}: {len(q['options'])} options (expected 4)")
        if not 0 <= q["answer"] < len(q["options"]):
            out["problems"].append(f"q{i + 1}: answer index {q['answer']} out of range")
        if len(set(q["options"])) != len(q["options"]):
            out["problems"].append(f"q{i + 1}: duplicate options")
    out["problems"].extend(formula_problems(draft))
    out["answer_positions"] = dict(Counter(q["answer"] for q in draft["quiz"]))
    if len(draft["quiz"]) >= 4 and max(out["answer_positions"].values()) > 0.6 * len(draft["quiz"]):
        out["problems"].append("quiz answers mostly at the same position")
    return out


# ---------------------------------------------------------------- back-translation + chrF
def chrf(hyp: str, ref: str, n=6, beta=2.0) -> float:
    """chrF (character n-gram F-score, as in sacreBLEU's chrF2 with word order 0), 0-100."""
    hyp, ref = re.sub(r"\s+", "", hyp), re.sub(r"\s+", "", ref)
    precs, recs = [], []
    for k in range(1, n + 1):
        h = Counter(hyp[i:i + k] for i in range(len(hyp) - k + 1))
        r = Counter(ref[i:i + k] for i in range(len(ref) - k + 1))
        if not h or not r:
            continue
        match = sum((h & r).values())
        precs.append(match / sum(h.values()))
        recs.append(match / sum(r.values()))
    if not precs:
        return 0.0
    p, r = sum(precs) / len(precs), sum(recs) / len(recs)
    if p + r == 0:
        return 0.0
    return round(100 * (1 + beta ** 2) * p * r / (beta ** 2 * p + r), 1)


def back_translate(texts):
    """Hindi → English with AI4Bharat IndicTrans2 (needs requirements-genai.txt)."""
    try:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        try:
            from IndicTransToolkit.processor import IndicProcessor
        except ImportError:
            from IndicTransToolkit import IndicProcessor
    except ImportError:
        sys.exit("--backtranslate needs: .venv/bin/pip install -r requirements-genai.txt")
    name = "ai4bharat/indictrans2-indic-en-dist-200M"
    tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(name, trust_remote_code=True).eval()
    ip = IndicProcessor(inference=True)
    out = []
    for text in texts:
        sents = sentences(text) or [""]
        batch = ip.preprocess_batch(sents, src_lang="hin_Deva", tgt_lang="eng_Latn")
        enc = tok(batch, truncation=True, padding="longest", return_tensors="pt")
        with torch.no_grad():
            gen = model.generate(**enc, num_beams=5, max_length=256)
        dec = tok.batch_decode(gen, skip_special_tokens=True, clean_up_tokenization_spaces=True)
        out.append(" ".join(ip.postprocess_batch(dec, lang="eng_Latn")))
    return out


# ---------------------------------------------------------------- pack + report
def pack_to_draft(p):
    """Rebuild the generator's draft shape from a (possibly teacher-edited) pack, for --recheck."""
    lv = lambda v: {k: v for k in LEVEL_IDS} if isinstance(v, str) else {k: v.get(k, "") for k in LEVEL_IDS}
    last = p["sections"][-1]["id"]
    return {
        "title": lv(p["title"]),
        "sections": [{"id": s["id"], "heading": lv(s["heading"]), "text": lv(s["text"]),
                      "example": lv(s.get("example") or "")} for s in p["sections"]],
        "glossary": p.get("glossary", []),
        "quiz": [{"section_id": q.get("section", last), "question": q["question"], "options": q["options"],
                  "answer": q["answer"], "explanation": q.get("explanation", "")} for q in p.get("quiz", [])],
        "formulas": [{"id": k, "mathml": v["mathml"], "speech": lv(v["speech"])} for k, v in (p.get("formulas") or {}).items()],
    }


def to_pack(draft, args, models, existing_version):
    sections = []
    for s in draft["sections"]:
        sec = {"id": s["id"], "heading": s["heading"], "text": s["text"]}
        if any(v.strip() for v in s["example"].values()):
            sec["example"] = s["example"]
        sections.append(sec)
    copied = [lvl for lvl in ("english", "original") if getattr(args, "en" if lvl == "english" else "hi")]
    quiz = [{"id": f"q{i + 1}", "question": q["question"], "options": q["options"],
             "answer": q["answer"], "explanation": q["explanation"], "section": q["section_id"]}
            for i, q in enumerate(draft["quiz"])]
    return {
        "schema": 1, "id": args.id, "version": existing_version + 1,
        "title": draft["title"]["original"], "subject": args.subject, "grade": args.grade,
        **({"audience": "diploma"} if getattr(args, "audience", "school") == "diploma" else {}),
        "titles": draft["title"],  # per reading level, so the chapter header follows the level
        "subjects": {"english": SUBJECT_EN.get(args.subject, args.subject)},
        "lang": "hi-IN", "quizLang": "hi-IN",
        "source": {
            "title": args.source_title or ", ".join(Path(p).name for p in (args.en, args.hi) if p),
            "copiedLevels": copied,
            "generatedBy": models["gen"], "checkedBy": models["check"],
            "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "review": {"status": "pending"},
        "levels": levels_for(copied), "defaultLevel": "simple",
        "sections": sections, "glossary": draft["glossary"], "quiz": quiz,
        **({"formulas": {f["id"]: {"mathml": f["mathml"], "speech": f["speech"]} for f in draft["formulas"]}}
           if draft.get("formulas") else {}),
        "files": [], "bytes": 0,
    }


def report_status(pack):
    """Status line of the review report: pending, or who approved it and when (a --recheck of an approved pack)."""
    rv = pack.get("review") or {}
    if rv.get("status") == "approved":
        by = f" by {rv['by']}" if rv.get("by") else ""
        on = f" on {rv['date']}" if rv.get("date") else ""
        return (f"**Status: approved{by}{on}.** This report re-checks the approved version "
                f"({dt.datetime.now(dt.timezone.utc):%Y-%m-%d}).")
    return ("**Status: pending teacher review.** Read the chapter in the app at every level, fix anything "
            "below in `pack.json`, then run `tools/approve_pack.py " + pack["id"] + " --reviewer <name or role>`.")


def write_report(rdir: Path, pack, local, claims, bt):
    flagged = [c for c in claims if c["verdict"] != "supported"]
    src = pack.get("source") or {}
    rate = len(flagged) / max(1, len(claims))
    L = [f"# Review: {pack['id']} (v{pack['version']})", "",
         f"Generated by {src.get('generatedBy', 'hand')}, fact-checked by {src.get('checkedBy')}, "
         f"{src.get('generatedAt', '')}.", "",
         report_status(pack), "",
         "## Summary", "",
         f"- Sections: {len(pack['sections'])}, quiz questions: {len(pack['quiz'])}, glossary: {len(pack['glossary'])}",
         f"- Fact check: {len(claims)} items, **{len(flagged)} flagged ({rate:.0%} unsupported)**",
         f"- Easy Hindi: {local['easy_avg_words']} words per sentence on average, "
         f"{len(local['long_easy_sentences'])} sentences over {EASY_MAX_WORDS} words",
         f"- Quiz answer positions: {local['answer_positions']}"]
    for lvl, per in local["source_match"].items():
        low = {k: v for k, v in per.items() if v < 0.8}
        L.append(f"- `{lvl}` copied from source: {sum(per.values()) / max(1, len(per)):.0%} of sentences match"
                 + (f"; check {low}" if low else ""))
    if bt:
        L.append("- Back-translation chrF vs English source (higher = closer; easy Hindi is expected to score "
                 "lower than textbook Hindi): " + ", ".join(f"{k}: {v}" for k, v in bt["chrf_avg"].items()))
    if local["problems"]:
        L += ["", "## Problems (fix before approving)", ""] + [f"- {p}" for p in local["problems"]]
    if flagged:
        L += ["", "## Flagged by fact check", "", "| Part | Where | Verdict | Text | Note |", "|---|---|---|---|---|"]
        esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        L += [f"| {c['unit']} | {esc(c['where'])} | {c['verdict']} | {esc(c['text'])} | {esc(c['note'])} |" for c in flagged]
    if local["long_easy_sentences"]:
        L += ["", "## Long easy-Hindi sentences", ""]
        L += [f"- {x['section']} ({x['words']} words): {x['text']}" for x in local["long_easy_sentences"]]
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (rdir / "report.json").write_text(json.dumps(
        {"local": local, "fact_check": claims, "unsupported_rate": round(rate, 3), "backtranslation": bt},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rate, len(flagged)


def main(argv=None, client=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True, help="pack id = folder name (a-z 0-9 -)")
    ap.add_argument("--en", help="English chapter (.pdf/.txt/.md); its text becomes the 'english' level")
    ap.add_argument("--hi", help="Hindi textbook chapter; its text becomes the 'original' level")
    ap.add_argument("--pages", help="PDF pages to use, 1-based, e.g. 1-12 (same for both files)")
    ap.add_argument("--ocr", action="store_true", help="OCR the PDF pages with Tesseract (hin+eng)")
    ap.add_argument("--grade", type=int, help="class, e.g. 7; for --audience diploma the semester (required unless --recheck)")
    ap.add_argument("--page-images", choices=["auto", "on", "off"], default="auto",
                    help="also send the PDF pages as images, so formulas, tables and labels are read as printed "
                         "(auto: when the extracted text has broken formulas)")
    ap.add_argument("--audience", choices=["school", "diploma"], default="school",
                    help="school = Class 6-8 (default); diploma = polytechnic diploma engineering students")
    ap.add_argument("--subject", help="shown in the library, e.g. विज्ञान (required unless --recheck)")
    ap.add_argument("--source-title", help="e.g. 'NCERT Class 7 Science, Ch. 1 Nutrition in Plants (2023-24)'")
    ap.add_argument("--provider", choices=sorted(MODELS), default="anthropic")
    ap.add_argument("--region", help="AWS region for --provider bedrock")
    ap.add_argument("--model", help="override the generation model id")
    ap.add_argument("--check-model", help="override the fact-check model id")
    ap.add_argument("--backtranslate", action="store_true", help="IndicTrans2 back-translation + chrF")
    ap.add_argument("--save-extract", action="store_true", help="also write the extracted text to review/<id>/")
    ap.add_argument("--force", action="store_true", help="overwrite an existing pack (its version is bumped)")
    ap.add_argument("--recheck", action="store_true",
                    help="don't generate: re-run the checks on the existing (e.g. teacher-edited) pack.json and "
                         "rewrite the review report; pack.json is not changed")
    args = ap.parse_args(argv)

    from build_pack import ID_RE, PackError, build
    if not ID_RE.match(args.id):
        sys.exit("--id: lowercase letters, digits and hyphens only")
    if not (args.en or args.hi):
        sys.exit("give at least one source: --en and/or --hi")
    pack_dir, rdir = PACKS / args.id, REVIEW / args.id
    existing_version = 0
    if args.recheck:
        if not (pack_dir / "pack.json").exists():
            sys.exit(f"--recheck: packs/{args.id}/pack.json not found")
    elif args.grade is None or not args.subject:
        sys.exit("--grade and --subject are required when generating")
    elif (pack_dir / "pack.json").exists():
        if not args.force:
            sys.exit(f"packs/{args.id} exists; use --force to regenerate (its version will be bumped)")
        existing_version = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8")).get("version", 0)

    print("1/5 extract")
    sources = {}
    for lvl, path in (("english", args.en), ("original", args.hi)):
        if path:
            text = extract(Path(path), args.pages, args.ocr)
            if len(text.strip()) < 200:
                sys.exit(f"{path}: only {len(text.strip())} characters extracted; scanned PDF? try --ocr")
            if lvl == "original" and devanagari_share(text) < 0.5:
                sys.exit(f"{path}: extracted text is mostly not Devanagari (legacy Hindi font?); rerun with --ocr")
            if lvl == "original" and not args.ocr and (g := hindi_garble_score(text)) > 0.005:
                text = clean_hindi(text)
                print(f"    {lvl}: PDF font artefacts found ({g:.1%} of characters); cleaned "
                      f"(now {hindi_garble_score(text):.1%}). Check review/{args.id}/extract-original.txt "
                      "(--save-extract) or use --ocr if it still looks wrong")
            sources[lvl] = text
            print(f"    {lvl}: {len(text)} characters from {path}")
    images = []
    for lvl, path in (("english", args.en), ("original", args.hi)):
        if path and Path(path).suffix.lower() == ".pdf" and lvl in sources:
            score = math_garble_score(sources[lvl])
            if args.page_images == "on" or (args.page_images == "auto" and score > 0.12):
                images += page_images(Path(path), args.pages)
                print(f"    {lvl}: sending page images too ({score:.0%} of text lines look like broken formulas)")
    if args.save_extract:
        rdir.mkdir(parents=True, exist_ok=True)
        for lvl, text in sources.items():
            (rdir / f"extract-{lvl}.txt").write_text(text, encoding="utf-8")

    models = {"gen": args.model or MODELS[args.provider]["gen"], "check": args.check_model or MODELS[args.provider]["check"]}
    client = client or make_client(args.provider, args.region)
    meta = {"grade": args.grade, "subject": args.subject, "audience": args.audience}

    if args.recheck:
        pack = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8"))
        if (n := fix_formula_refs(pack)):
            (pack_dir / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            pack = build(pack_dir)
            print(f"    fixed {n} formula placeholders written as {{{{f1}}}} instead of {{{{f:f1}}}}")
        draft = pack_to_draft(pack)
        print(f"2/5 skip generation (--recheck): v{pack.get('version')} as it is on disk")
    else:
        print(f"2/5 generate with {models['gen']} (10-20 minutes for a full chapter)")
        draft = generate(client, args.provider, models["gen"], sources, meta, images)
        if (n := fix_formula_refs(draft)):
            print(f"    fixed {n} formula placeholders written as {{{{f1}}}} instead of {{{{f:f1}}}}")
        # save straight away: the checks below can fail (e.g. expired credentials) and generation is the costly part
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "draft.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pack = to_pack(draft, args, models, existing_version)
        pack_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            pack = build(pack_dir)
        except PackError as e:
            sys.exit(f"pack failed validation: {e}\n(draft kept at packs/{args.id}/pack.json and review/{args.id}/draft.json)")
        print(f"    saved packs/{args.id}/pack.json  v{pack['version']}  {pack['bytes'] / 1024:.0f} KB")
    print(f"    {len(draft['sections'])} sections, {len(draft['quiz'])} questions, {len(draft['glossary'])} glossary words")

    print("3/5 local checks")
    local = local_checks(draft, sources)

    print(f"4/5 fact check with {models['check']}")
    source_text = "\n\n".join(f'<source level="{k}">\n{v}\n</source>' for k, v in sources.items())
    try:
        claims = fact_check(client, models["check"], source_text, draft, images=images)
    except Exception as e:
        sys.exit(f"fact check failed: {e}\nThe pack is saved. Fix the cause (e.g. refresh credentials) and re-run "
                 f"the same command with --recheck instead of regenerating.")

    bt = None
    if args.backtranslate:
        if "english" not in sources:
            print("    skip back-translation: needs --en as the reference")
        else:
            print("    back-translate with IndicTrans2")
            secs = draft["sections"]
            bt = {"sections": {}, "chrf_avg": {}}
            for lvl in ("original", "simple"):
                outs = back_translate([s["text"][lvl] for s in secs])
                scores = [chrf(o, s["text"]["english"]) for o, s in zip(outs, secs)]
                bt["chrf_avg"][lvl] = round(sum(scores) / max(1, len(scores)), 1)
                for s, o, sc in zip(secs, outs, scores):
                    bt["sections"].setdefault(s["id"], {})[lvl] = {"back": o, "chrf": sc}

    print("5/5 write review report")
    if args.recheck:
        pack["source"] = dict(pack.get("source") or {}, checkedBy=models["check"])
    rate, nflag = write_report(rdir, pack, local, claims, bt)
    print(f"\nok  packs/{args.id}/pack.json  v{pack.get('version')}  review {(pack.get('review') or {}).get('status')}")
    print(f"    fact check: {nflag} flagged ({rate:.0%}); local problems: {len(local['problems'])}")
    print(f"    report: review/{args.id}/report.md")
    if (pack.get("review") or {}).get("status") == "pending":
        print(f"    next: teacher reads the report and the chapter in the app, edits pack.json, then:")
        print(f"          tools/approve_pack.py {args.id} --reviewer <name or role>; tools/build_pack.py")
    return pack

if __name__ == "__main__":
    main()
