#!/usr/bin/env python3
"""Add textbook figures to a pack's quiz questions, with spoken descriptions for blind students.

  1. Crop the figures out of the chapter PDF (pictures plus their labels and caption).
  2. Claude looks at the crops and the quiz together. For each question it picks the figure that helps a
     student understand it (or none), and writes a short alt text in the quiz language. The alt text is
     read aloud by 🔊 and by screen readers, so it must not give the answer away.
  3. Writes packs/<id>/img/<question>.jpg, sets quiz[i].image / imageAlt, bumps the version and puts the
     pack back to "pending" teacher review (new content), then rebuilds files/bytes.
  4. Writes review/<id>/figures.html: every crop, which question uses it, and the alt text, for the teacher.

Usage:
  .venv/bin/python tools/add_figures.py class7-science-life-processes-in-plants-hi \\
      --pdf Test_PDFs/NCERT_Class7_Jigyasa_Ch10_Life_Processes_in_Plants_HI.pdf --pages 1-14 \\
      --provider bedrock --region us-west-2
  --crops-only   only crop and write review/<id>/figures.html (no model call, pack unchanged)
  --remove       take all figures out of the quiz again

Use the PDF in the quiz language where there is one (its figure labels match the questions).
"""
import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_pack import MODELS, PACKS, REVIEW, make_client, message_json, parse_pages  # noqa: E402

MAX_PX = 640          # crop width in pixels (phones are ~360-420 CSS px wide)
JPEG_Q = 70
MIN_SIDE, MIN_AREA = 50, 9000      # points: smaller pieces are icons and decoration
VECTOR_MIN_STROKES = 8              # a vector diagram has at least this many strokes
VECTOR_MAX_TEXT = 250              # characters: more text than this inside makes it a table
MERGE_GAP = 14                      # points: pieces closer than this belong to one figure
MAX_PAGE_SHARE = 0.7                # a "figure" covering most of the page is a background
PART_LABEL = re.compile(r"^\s*\(([a-h]|[क-ञ])\)")  # "(a) Ideal resistor", "(ख)": one part of a multi-part figure
CAPTION = re.compile(r"^\s*(fig(ure)?\.?|चित्र|आकृति)\s*\d", re.I)

FIG_SCHEMA = {
    "type": "object",
    "properties": {"matches": {"type": "array", "items": {
        "type": "object",
        "properties": {"question": {"type": "string"}, "figure": {"type": "string"},
                       "alt": {"type": "string"}, "why": {"type": "string"}},
        "required": ["question", "figure", "alt", "why"], "additionalProperties": False}}},
    "required": ["matches"], "additionalProperties": False,
}

FIG_SYSTEM = """You add textbook figures to a multiple-choice quiz for Class 6-8 students in India. Some \
students are blind and hear the quiz through text-to-speech, so every figure you use needs a spoken description.

You get the quiz (with the correct answers) and numbered figures cropped from the chapter's PDF pages.

For EACH question return one match:
- "figure": the id of the one figure that helps a student understand THIS question (it shows the thing the \
question is about), or "" if none fits. Most questions will have no figure; that is fine. Never attach a \
figure that is decorative, cut off, mostly text, or only loosely related.
- Do NOT attach a figure whose labels or content give away the correct answer, or rule out the wrong options. \
The quiz is used for pre/post testing, so a figure must not make the question easier to guess.
- "alt": if a figure is attached, describe it in the quiz language, in 1-2 short, plain sentences (under 200 \
characters), as you would to a blind classmate, so they get what a sighted student sees. A figure with several parts, \
(a), (b), (c), is described part by part, every part in order, one short sentence each, naming the part: \
"चित्र के पहले भाग में …, दूसरे भाग में …" / "The first part shows …, the second part …" (up to 150 characters a part). In Hindi, start with \
"चित्र में"; in English, start with "The picture shows". Describe only what is drawn, not what it means. \
It must not contain or hint at the correct answer. No colons, brackets or abbreviations (it is read aloud). \
"" if no figure.
- "why": one short English sentence for the teacher reviewer: why this figure (or why none).
A figure may be used for more than one question."""


SEC_SYSTEM = """You add textbook figures to the sections of a study chapter for Class 6-8 students in India. Some \
students are blind and hear the chapter through text-to-speech, so every figure you use needs a spoken description.

You get the chapter's sections and numbered figures cropped from its PDF pages.

For EACH section return one match:
- "figure": the id of the one figure that best shows what THIS section explains (a labelled diagram, an \
experiment set-up, a photo of the thing described), or "" if none fits. Use each figure for at most one \
section. Never use a figure that is decorative, a cartoon of children talking, cut off, mostly text, or only \
loosely related.
- "alt": if a figure is attached, a description for each reading level, in that level's language: \
{levels}. Describe what is drawn and what its labels say, in 1-3 short sentences (under 300 characters), as \
you would to a blind classmate. A figure with several parts, \
(a), (b), (c), is described part by part, every part in order, one short sentence each, naming the part: \
"चित्र के पहले भाग में …, दूसरे भाग में …" / "The first part shows …, the second part …" (up to 150 characters a part). The easy level uses very simple words and short sentences. Start with \
"चित्र में" in Hindi and "The picture shows" in English. No colons, brackets or abbreviations (it is read \
aloud). Empty strings if no figure.
- "why": one short English sentence for the teacher reviewer."""


def sec_schema(level_ids):
    return {"type": "object", "properties": {"matches": {"type": "array", "items": {
        "type": "object",
        "properties": {"section": {"type": "string"}, "figure": {"type": "string"},
                       "alt": {"type": "object", "properties": {k: {"type": "string"} for k in level_ids},
                               "required": list(level_ids), "additionalProperties": False},
                       "why": {"type": "string"}},
        "required": ["section", "figure", "alt", "why"], "additionalProperties": False}}},
        "required": ["matches"], "additionalProperties": False}


def merge(rects, gap):
    import pymupdf
    rects = [pymupdf.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        out = []
        while rects:
            r = rects.pop()
            grown = True
            while grown:
                grown = False
                for o in rects[:]:
                    if (r + (-gap, -gap, gap, gap)).intersects(o):
                        r |= o
                        rects.remove(o)
                        grown = changed = True
            out.append(r)
        rects = out
    return rects


def find_figures(pdf: Path, pages=None, vector=None):
    """Crop candidate figures: [{id, page, caption, jpeg(bytes), w, h}].
    vector: also take diagrams drawn as vector graphics. None = only if the pages have no picture figures at all
    (technical books draw circuits and graphs; in books with photos and drawings the vector bits are decoration)."""
    if vector is None:
        return find_figures(pdf, pages, False) or find_figures(pdf, pages, True)
    import pymupdf
    doc = pymupdf.open(pdf)
    pages = pages or range(len(doc))
    pages = list(pages)
    infos = {pno: doc[pno].get_image_info(xrefs=True) for pno in pages}
    # the same image on many pages is a watermark, page border or margin decoration, never a figure
    # (matched by pixel size: the PDF often stores the same stamp as a new image object on every page)
    key = lambda i: (i["width"], i["height"])  # noqa: E731
    seen = {}
    for pno, info in infos.items():
        for k in {key(i) for i in info}:
            seen[k] = seen.get(k, 0) + 1
    repeated = {k for k, c in seen.items() if c >= max(3, 0.3 * len(pages))}
    figs = []
    for pno in pages:
        page = doc[pno]
        area = page.rect.get_area()
        pics = [pymupdf.Rect(i["bbox"]) & page.rect for i in infos[pno] if key(i) not in repeated]
        pics = [r for r in pics if r.width > 8 and r.height > 8 and r.get_area() < MAX_PAGE_SHARE * area
                and not (r.height < 55 and r.width > 3 * r.height)   # thin strips are headings/banners drawn as images
                and not (r.width < 55 and r.height > 3 * r.width)]   # ...or coloured bars down the page edge
        blocks = [b for b in page.get_text("blocks") if b[6] == 0]
        strokes = [d["rect"] for d in page.get_drawings()]
        # diagrams drawn as vector graphics (circuits, graphs, many technical books): clusters of many strokes.
        # Page-wide rules, single frames around a box of text and fraction bars have too few strokes to count.
        # A straight horizontal or vertical line has a zero-height (or zero-width) box, which PyMuPDF treats as empty:
        # it never intersects or joins anything, so circuit wires never formed a diagram. Here every stroke gets at
        # least 1 point each way. (Only for vector diagrams: the arrows joined to pictures below are unchanged.)
        thick = lambda d: d + (-0.5 * (d.width < 1), -0.5 * (d.height < 1), 0.5 * (d.width < 1), 0.5 * (d.height < 1))  # noqa: E731
        lines = [thick(d) for d in strokes if not (d.width > 0.6 * page.rect.width and d.height < 4)
                 and d.get_area() < 0.5 * area]
        for c in merge(lines, MERGE_GAP) if vector else []:
            inside = sum(len(b[4].strip()) for b in blocks
                         if pymupdf.Point((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) in c)
            # (a box full of text is a table or a boxed note, already in the chapter text: not a figure)
            if sum(1 for d in lines if d in c + (-1, -1, 1, 1)) >= VECTOR_MIN_STROKES and inside < VECTOR_MAX_TEXT:
                pics.append(c)
        for r in merge(pics, MERGE_GAP):
            if min(r.width, r.height) < MIN_SIDE or r.get_area() < MIN_AREA or r.get_area() > MAX_PAGE_SHARE * area:
                continue
            core = pymupdf.Rect(r)
            # first with the arrows, label boxes and neighbouring pieces; if that grows over most of the page,
            # once more with the picture and its labels only
            for full in (True, False):
                r = pymupdf.Rect(core)
                # arrows, leader lines and label boxes drawn as vector graphics around the picture (small ones only,
                # judged against the picture itself so a page frame or activity box can't pull in the page)
                for d in (strokes if full else []):
                    if d.intersects(core + (-10, -10, 10, 10)) and d.get_area() < 0.5 * core.get_area() and d.width < 0.9 * page.rect.width:
                        r |= d

                def take_whole_pictures(r):  # a picture the box only partly covers is part of the same figure
                    for _ in range(5):
                        grown = False
                        for o in pics:  # (not big backgrounds or other figures: only pieces no bigger than the core)
                            if o.intersects(r) and o not in r and o.get_area() <= 1.5 * core.get_area() \
                                    and (o & r).get_area() >= 0.1 * o.get_area():
                                r |= o
                                grown = True
                        if not grown:
                            break
                    return r

                r = take_whole_pictures(r) if full else r
                caption, labels, caps = "", set(), set()
                # two passes: labels next to the picture, then the next line of a two-line label. Each pass judges
                # closeness against the box from the pass before, so the box can't snowball over the page.
                for _ in range(2):
                    r0 = pymupdf.Rect(r)
                    for n, b in enumerate(blocks):
                        br = pymupdf.Rect(b[:4])
                        text = " ".join(b[4].split())
                        # labels: short text whose middle is on or just beside the picture (not the paragraph next to it)
                        mid = pymupdf.Point((br.x0 + br.x1) / 2, (br.y0 + br.y1) / 2)
                        label = mid in (r0 + (-25, -25, 25, 25)) and br.height < 70 and br.width <= max(170, 0.7 * r0.width)
                        cap = bool(CAPTION.match(text)) and br.x0 < r0.x1 and br.x1 > r0.x0 and (
                            0 <= br.y0 - r0.y1 < 40 or 0 <= r0.y0 - br.y1 < 40)
                        if cap:  # kept for the model (says what the figure is), but left out of the crop: captions
                            caption = text  # often name the very concept a question asks about
                            caps.add(n)
                        elif label:
                            r |= br
                            labels.add(n)
                r = take_whole_pictures(r) if full else r
                r = (r + (-6, -6, 6, 6)) & page.rect
                if r.get_area() <= (0.4 if full else MAX_PAGE_SHARE) * area:  # a big picture on its own is fine
                    break
            else:  # a layout, not one figure
                continue
            # Text in the box that is not a label (a paragraph beside the picture, a caption, a sliced line at the
            # edge) is erased from a copy of the page before rendering. The box itself is never shrunk, so the
            # picture is never cut.
            for n, b in enumerate(blocks):  # any caption-like line in the box (also one picked up as a "label")
                if CAPTION.match(" ".join(b[4].split())) and pymupdf.Rect(b[:4]).intersects(r):
                    caps.add(n)
            for _ in range(3):  # the next lines of a caption that runs over two or three lines
                for n, b in enumerate(blocks):
                    br = pymupdf.Rect(b[:4])
                    if n not in caps and any(0 <= br.y0 - pymupdf.Rect(blocks[c][:4]).y1 < 6 and br.x0 < pymupdf.Rect(blocks[c][:4]).x1
                                             and br.x1 > pymupdf.Rect(blocks[c][:4]).x0 for c in caps):
                        caps.add(n)
            labels -= caps
            parts = sorted({m.group(1) for n in labels for ln in blocks[n][4].splitlines() if (m := PART_LABEL.match(ln))})
            keep = [pymupdf.Rect(blocks[n][:4]) for n in labels]
            erase = [pymupdf.Rect(b[:4]) for n, b in enumerate(blocks) if n not in labels and pymupdf.Rect(b[:4]).intersects(r)
                     and (n in caps or not any(pymupdf.Rect(b[:4]).intersects(k) for k in keep))]
            # the same figure reached from two of its pieces: keep the first crop only
            if any(f["page"] == pno + 1 and (f["rect"] & r).get_area() > 0.5 * min(f["rect"].get_area(), r.get_area())
                   for f in figs):
                continue
            rpage = page
            if erase:
                rdoc = pymupdf.open(pdf)
                rpage = rdoc[pno]
                for e in erase:
                    rpage.add_redact_annot(e, fill=False)
                rpage.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                       text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            zoom = min((MAX_PX - 1) / r.width, 3)  # -1: pixmap sizes round up
            pix = rpage.get_pixmap(clip=r, matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            figs.append({"id": f"F{len(figs) + 1}", "page": pno + 1, "caption": caption, "rect": r, "parts": parts,
                         "jpeg": pix.tobytes("jpeg", jpg_quality=JPEG_Q), "w": pix.width, "h": pix.height})
    return figs


def figure_label(f):
    parts = f.get("parts") or []
    many = f"; it has {len(parts)} parts, " + ", ".join(f"({x})" for x in parts) + ": describe every part" if len(parts) > 1 else ""
    return f"Figure {f['id']} (page {f['page']}{', caption ' + f['caption'] if f['caption'] else ''}{many}):"


def parts_problem(alt, parts):
    """A multi-part figure's description must cover every part (it names each: पहले भाग / the first part …)."""
    if len(parts) < 2:
        return None
    said = len(re.findall(r"भाग|\bparts?\b|\bpanels?\b", alt, re.I))
    return None if said >= len(parts) else f"describes {said} of the figure's {len(parts)} parts"


def figure_blocks(figs):
    out = []
    for f in figs:
        out.append({"type": "text", "text": figure_label(f)})
        out.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                "data": base64.b64encode(f["jpeg"]).decode()}})
    return out


def ask(client, model, system, content, schema, what):
    with client.messages.stream(
        model=model, max_tokens=32000, system=system, messages=[{"role": "user", "content": content}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": schema}},
    ) as stream:
        msg = stream.get_final_message()
    return message_json(msg, what)["matches"]


WHO = "Class 6-8 students"  # set from the pack in main(): who the descriptions are written for


def for_who(system):
    return system.replace("Class 6-8 students", WHO)


def match_sections(client, model, pack, figs):
    ids = [lvl["id"] for lvl in pack["levels"]]
    pick = lambda v, k: v if isinstance(v, str) else (v.get(k) or next(iter(v.values()), ""))  # noqa: E731
    main_lvl = next((k for k in ("original", "english") if k in ids), ids[0])
    secs = [{"id": sec["id"], "heading": pick(sec["heading"], main_lvl), "text": pick(sec["text"], main_lvl)[:700]}
            for sec in pack["sections"]]
    levels = "; ".join(f'"{lvl["id"]}" = {lvl["label"]} ({lvl["lang"]})' for lvl in pack["levels"])
    content = [{"type": "text", "text": f"<sections>\n{json.dumps(secs, ensure_ascii=False, indent=1)}\n</sections>"}]
    return ask(client, model, for_who(SEC_SYSTEM).replace("{levels}", levels), content + figure_blocks(figs), sec_schema(ids),
               "section figure matching")


def check_section_match(m, ids, fig_ids, parts=()):
    if not m["figure"]:
        return []
    errs = [] if m["figure"] in fig_ids else [f"unknown figure {m['figure']}"]
    for k in ids:
        alt = (m["alt"].get(k) or "").strip()
        if not alt:
            errs.append(f"no {k} description")
        elif len(alt) > 360 + 170 * max(0, len(parts) - 1) or re.search(r"[:()\[\]]", alt):
            errs.append(f"{k} description too long or has a colon/bracket")
        elif (e := parts_problem(alt, parts)):
            errs.append(f"{k} {e}")
    return errs


def match_figures(client, model, quiz, quiz_lang, figs):
    qs = [{"id": q["id"], "question": q["question"], "options": q["options"],
           "correct": q["options"][q["answer"]]} for q in quiz]
    content = [{"type": "text", "text": f"Quiz language: {quiz_lang}\n<quiz>\n{json.dumps(qs, ensure_ascii=False, indent=1)}\n</quiz>"}]
    for f in figs:
        content.append({"type": "text", "text": figure_label(f)})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode(f["jpeg"]).decode()}})
    with client.messages.stream(
        model=model, max_tokens=32000, system=for_who(FIG_SYSTEM), messages=[{"role": "user", "content": content}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": FIG_SCHEMA}},
    ) as stream:
        msg = stream.get_final_message()
    return message_json(msg, "figure matching")["matches"]


def vnorm(s):
    return re.sub(r"[^\w\s]", " ", s.lower()).split()


def check_match(m, q, fig_ids, parts=()):
    """Problems with one match (empty list = fine)."""
    if not m["figure"]:
        return []
    errs = []
    if m["figure"] not in fig_ids:
        errs.append(f"unknown figure {m['figure']}")
    alt = m["alt"].strip()
    if not alt:
        errs.append("figure without alt text")
    if len(alt) > 260 + 170 * max(0, len(parts) - 1):
        errs.append("alt text too long")
    if alt and (e := parts_problem(alt, parts)):
        errs.append(f"alt text {e}")
    if re.search(r"[:()\[\]]", alt):
        errs.append("alt text has a colon or bracket (read aloud)")
    correct = " ".join(vnorm(q["options"][q["answer"]]))
    # a give-away only if the answer is in the alt text but not already in the question itself
    if len(correct) > 3 and correct in " ".join(vnorm(alt)) and correct not in " ".join(vnorm(q["question"])):
        errs.append("alt text contains the correct answer")
    return errs


def write_sheet(rdir: Path, pack, figs, used, name="figures.html"):
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "figures").mkdir(exist_ok=True)
    for old in (rdir / "figures").glob("F*.jpg"):
        old.unlink()
    rows = []
    for f in figs:
        (rdir / "figures" / f"{f['id']}.jpg").write_bytes(f["jpeg"])
        uses = "".join(f"<p><b>{html.escape(q)}</b> {html.escape(qtext)}<br><i>alt:</i> {html.escape(alt)}<br>"
                       f"<small>{html.escape(why)}</small></p>" for q, qtext, alt, why in used.get(f["id"], []))
        rows.append(f"<tr><td><b>{f['id']}</b><br>p. {f['page']}<br>{html.escape(f['caption'])}</td>"
                    f"<td><img src='figures/{f['id']}.jpg' width='{min(f['w'], 320)}'></td><td>{uses or '—'}</td></tr>")
    (rdir / name).write_text(
        "<!doctype html><meta charset=utf-8><title>Figures: " + html.escape(pack["id"]) + "</title>"
        "<style>body{font-family:sans-serif}td{vertical-align:top;border-bottom:1px solid #ccc;padding:6px}</style>"
        f"<h1>Figures for {html.escape(pack['id'])}</h1><p>{len(figs)} cropped from the PDF. "
        "Check each used figure and its description (it is read aloud; in the quiz it must not give the answer away).</p>"
        "<table>" + "".join(rows) + "</table>\n", encoding="utf-8")


def save_pack(pdir: Path, pack, note="quiz figures added; check review/<id>/figures.html"):
    import build_pack
    pack["version"] += 1  # every change gets a new version, so phones that have the chapter are offered the update
    old = (pack.get("review") or {}).get("note", "")
    keep = old.split(" | ")[0] if old.startswith("PRIVATE TEST") else ""  # a private-test warning stays
    pack["review"] = {"status": "pending", "note": f"{keep} | {note}" if keep else note}
    (pdir / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_pack.build(pdir)


def add_to_sections(args, pack, pdir, rdir, figs, client, clear):
    ids = [lvl["id"] for lvl in pack["levels"]]
    saved = rdir / "figures-sections.json"
    if args.reuse:
        matches = json.loads(saved.read_text(encoding="utf-8"))["matches"]
    else:
        client = client or make_client(args.provider, args.region)
        model = args.model or MODELS[args.provider]["gen"]
        matches = match_sections(client, model, pack, figs)
        rdir.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps({"pdf": args.pdf.name, "pages": args.pages, "model": model, "matches": matches},
                                    ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    by_id = {f["id"]: f for f in figs}
    smap = {sec["id"]: sec for sec in pack["sections"]}
    clear()
    used, problems, taken = {}, [], set()
    (pdir / "img").mkdir(exist_ok=True)
    for m in matches:
        sec = smap.get(m["section"])
        if not sec or not m["figure"]:
            continue
        errs = check_section_match(m, ids, by_id, (by_id.get(m["figure"]) or {}).get("parts", ()))
        if m["figure"] in taken:
            errs.append("figure already used for another section")
        if errs:
            problems.append(f"{m['section']} → {m['figure']}: {'; '.join(errs)} (not attached)")
            continue
        taken.add(m["figure"])
        rel = f"img/sec-{sec['id']}.jpg"
        (pdir / rel).write_bytes(by_id[m["figure"]]["jpeg"])
        sec["image"], sec["imageAlt"] = rel, {k: m["alt"][k].strip() for k in ids}
        head = sec["heading"] if isinstance(sec["heading"], str) else next(iter(sec["heading"].values()))
        used.setdefault(m["figure"], []).append((sec["id"], head, " / ".join(sec["imageAlt"].values()), m["why"]))
    write_sheet(rdir, pack, figs, used, "figures-sections.html")
    save_pack(pdir, pack, "section figures added; check review/<id>/figures-sections.html")
    print(f"{sum(len(v) for v in used.values())}/{len(pack['sections'])} sections got a figure; review {rdir / 'figures-sections.html'}")
    for p in problems:
        print("  skipped:", p)
    return 0


def main(argv=None, client=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("id")
    ap.add_argument("--pdf", type=Path, help="chapter PDF to crop figures from (needed unless --remove)")
    ap.add_argument("--pages", help="pages, e.g. 1-14 (default: all)")
    ap.add_argument("--provider", choices=list(MODELS), default="anthropic")
    ap.add_argument("--region")
    ap.add_argument("--model")
    ap.add_argument("--crops-only", action="store_true")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--reuse", action="store_true", help="re-apply the saved matches in review/<id>/figures.json (no model call)")
    ap.add_argument("--sections", action="store_true", help="add figures to the chapter's sections instead of the quiz")
    args = ap.parse_args(argv)

    pdir = PACKS / args.id
    pack = json.loads((pdir / "pack.json").read_text(encoding="utf-8"))
    global WHO
    WHO = (f"polytechnic diploma students (semester {pack.get('grade')})" if pack.get("audience") == "diploma"
           else "Class 6-8 students")
    quiz = pack.get("quiz", [])
    img_dir = pdir / "img"

    items = pack["sections"] if args.sections else quiz
    prefix = "sec-" if args.sections else ""  # img/sec-<section>.jpg or img/<question>.jpg

    def clear():  # only this target's figures: the other's stay
        for it in items:
            if it.pop("image", None):
                (pdir / f"img/{prefix}{it['id']}.jpg").unlink(missing_ok=True)
            it.pop("imageAlt", None)
            for tr in (it.get("tr") or {}).values():
                tr.pop("imageAlt", None)

    if args.remove:
        clear()
        save_pack(pdir, pack)
        print(f"removed {'section' if args.sections else 'quiz'} figures from {args.id}")
        return 0
    if not args.pdf:
        ap.error("--pdf is required")

    import pymupdf
    n = len(pymupdf.open(args.pdf))
    pages = parse_pages(args.pages, n) if args.pages else None
    figs = find_figures(args.pdf, pages)
    print(f"{len(figs)} figures cropped from {args.pdf.name}")
    rdir = REVIEW / args.id
    sheet = "figures-sections.html" if args.sections else "figures.html"
    if args.crops_only or not figs:
        write_sheet(rdir, pack, figs, {}, sheet)
        print(f"see {rdir / sheet}")
        return 0
    if args.sections:
        return add_to_sections(args, pack, pdir, rdir, figs, client, clear)

    saved = rdir / "figures.json"
    if args.reuse:
        matches = json.loads(saved.read_text(encoding="utf-8"))["matches"]
    else:
        client = client or make_client(args.provider, args.region)
        model = args.model or MODELS[args.provider]["gen"]
        matches = match_figures(client, model, quiz, pack.get("quizLang") or pack["lang"], figs)
        rdir.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps({"pdf": args.pdf.name, "pages": args.pages, "model": model, "matches": matches},
                                    ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    by_id = {f["id"]: f for f in figs}
    qmap = {q["id"]: q for q in quiz}
    clear()
    if any(q.get("tr") for q in quiz):  # translated picture descriptions would no longer match
        for q in quiz:
            q.pop("tr", None)
        print("  note: the quiz translation was removed; run tools/translate_quiz.py again")
    used, problems = {}, []
    img_dir.mkdir(exist_ok=True)
    for m in matches:
        q = qmap.get(m["question"])
        if not q or not m["figure"]:
            continue
        errs = check_match(m, q, by_id, (by_id.get(m["figure"]) or {}).get("parts", ()))
        if errs:
            problems.append(f"{m['question']} → {m['figure']}: {'; '.join(errs)} (not attached)")
            continue
        rel = f"img/{q['id']}.jpg"
        (pdir / rel).write_bytes(by_id[m["figure"]]["jpeg"])
        q["image"], q["imageAlt"] = rel, m["alt"].strip()
        used.setdefault(m["figure"], []).append((q["id"], q["question"], q["imageAlt"], m["why"]))
    write_sheet(rdir, pack, figs, used)
    save_pack(pdir, pack)
    n_used = sum(len(v) for v in used.values())
    print(f"{n_used}/{len(quiz)} questions got a figure; review {rdir / 'figures.html'}")
    for p in problems:
        print("  skipped:", p)
    print(f"{args.id} is now v{pack['version']}, pending review: tools/approve_pack.py {args.id} --reviewer <name>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
