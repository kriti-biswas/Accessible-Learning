#!/usr/bin/env python3
"""Add an English (or other reading-level) version of a pack's quiz, so the test follows the reading level.

Claude Opus 5.5 translates every question, option, explanation and figure description from the quiz language
into the language of the target reading level, using the words of that level's textbook (review/<id>/extract-
<level>.txt, if there). Options keep their order, so answers and pre/post scores stay comparable.
Result: quiz[i].tr[<level>] = {question, options, explanation[, imageAlt]}; the pack goes back to pending review.

Usage:
  .venv/bin/python tools/translate_quiz.py class7-science-life-processes-in-plants-hi --provider bedrock --region us-west-2
  --level english (default)   --remove   take the translation out again
  --glossary   translate the glossary ("difficult words") instead: glossary[i].tr[<level>] = {term, meaning}
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_pack import FORMULA_REF, MODELS, PACKS, REVIEW, make_client, message_json  # noqa: E402

TR_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"}, "question": {"type": "string"},
                       "options": {"type": "array", "items": {"type": "string"}},
                       "explanation": {"type": "string"}, "imageAlt": {"type": "string"}},
        "required": ["id", "question", "options", "explanation", "imageAlt"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}

TR_SYSTEM = """You translate a multiple-choice quiz for {who} in India into {target}.
- Translate faithfully: same meaning, same difficulty, nothing added or left out. Keep every option, in the \
same order, so the correct answer stays at the same position. Do not make the correct option stand out \
(similar length and style for all options).
- Use the words the {target} textbook uses for each concept (the textbook text is given, if available), and \
plain words a student of that age knows.
- Names of people and of pots/test tubes marked with letters (क, ख, ग) become A, B, C in English, consistently \
in the question, options and explanation.
- "imageAlt" is a spoken description of a picture: translate it the same way, with no colons or brackets. \
"" if the item has none.
- Formulas appear as placeholders like {{{{f:ohm}}}}: copy each one exactly, unchanged, in the same field (question, \
the same option, explanation). Keep symbols, numbers and SI units exactly as they are.
Return one item per question, with the same id."""


GL_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"n": {"type": "integer"}, "term": {"type": "string"}, "meaning": {"type": "string"}},
        "required": ["n", "term", "meaning"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}

GL_SYSTEM = """You translate the glossary ("difficult words") of a study chapter for {who} in India into {target}.
For each entry give the term as the {target} textbook names it (the textbook text is given, if available) and \
a short, plain meaning in {target}, as faithful to the original meaning as possible. Keep symbols, numbers, SI units \
and formula placeholders like {{{{f:f1}}}} exactly. Return one item per entry, with the same n."""


def check_glossary(items, glossary):
    by = {i["n"]: i for i in items}
    errs = []
    for n, g in enumerate(glossary):
        it = by.get(n)
        if not it or not it["term"].strip() or not it["meaning"].strip():
            errs.append(f"entry {n + 1}: missing or empty")
        elif sorted(FORMULA_REF.findall(g["term"] + g["meaning"])) != sorted(FORMULA_REF.findall(it["term"] + it["meaning"])):
            errs.append(f"entry {n + 1}: formula placeholders changed")
    return errs


def check(items, quiz):
    errs = []
    by = {i["id"]: i for i in items}
    for q in quiz:
        it = by.get(q["id"])
        if not it:
            errs.append(f"{q['id']}: missing")
            continue
        if len(it["options"]) != len(q["options"]) or not all(o.strip() for o in it["options"]):
            errs.append(f"{q['id']}: option count changed or empty option")
        if not it["question"].strip():
            errs.append(f"{q['id']}: empty question")
        if q.get("imageAlt") and (not it["imageAlt"].strip() or re.search(r"[:()\[\]]", it["imageAlt"])):
            errs.append(f"{q['id']}: picture description missing or has a colon/bracket")
        fields = [("question", q["question"], it["question"]), ("explanation", q.get("explanation", ""), it["explanation"])]
        fields += [(f"option {j + 1}", o, it["options"][j]) for j, o in enumerate(q["options"]) if j < len(it["options"])]
        for name, a, b in fields:
            if sorted(FORMULA_REF.findall(a or "")) != sorted(FORMULA_REF.findall(b or "")):
                errs.append(f"{q['id']}: formula placeholders changed in the {name}")
    return errs


def save(pdir, pack, note="quiz translation added; check it in the app"):
    import build_pack
    pack["version"] += 1  # every change gets a new version, so phones that have the chapter are offered the update
    old = (pack.get("review") or {}).get("note", "")
    keep = old.split(" | ")[0] if old.startswith("PRIVATE TEST") else ""  # a private-test warning stays
    pack["review"] = {"status": "pending", "note": f"{keep} | {note}" if keep else note}
    (pdir / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_pack.build(pdir)


def main(argv=None, client=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("id")
    ap.add_argument("--level", default="english")
    ap.add_argument("--provider", choices=list(MODELS), default="anthropic")
    ap.add_argument("--region")
    ap.add_argument("--model")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--glossary", action="store_true", help="translate the glossary, not the quiz")
    args = ap.parse_args(argv)

    pdir = PACKS / args.id
    pack = json.loads((pdir / "pack.json").read_text(encoding="utf-8"))
    quiz = pack.get("quiz", [])
    level = next((lvl for lvl in pack["levels"] if lvl["id"] == args.level), None)
    if not level:
        sys.exit(f"{args.id} has no reading level {args.level!r}")
    who = (f"polytechnic diploma students (semester {pack.get('grade')})" if pack.get("audience") == "diploma"
           else f"Class {pack.get('grade') or '6-8'} school students")
    if args.glossary:
        return translate_glossary(args, pdir, pack, level, who, client)
    if args.remove:
        for q in quiz:
            (q.get("tr") or {}).pop(args.level, None)
            if q.get("tr") == {}:
                q.pop("tr")
        save(pdir, pack)
        print(f"removed the {args.level} quiz from {args.id}")
        return 0

    src = REVIEW / args.id / f"extract-{args.level}.txt"
    textbook = src.read_text(encoding="utf-8")[:60000] if src.is_file() else ""
    qs = [{k: q[k] for k in ("id", "question", "options", "explanation", "imageAlt") if q.get(k)} for q in quiz]
    target = f"{level['label']} ({level['lang']})"
    content = (f"Quiz language: {pack.get('quizLang') or pack['lang']}. Translate into {target}.\n"
               + (f"<textbook>\n{textbook}\n</textbook>\n" if textbook else "")
               + f"<quiz>\n{json.dumps(qs, ensure_ascii=False, indent=1)}\n</quiz>")
    client = client or make_client(args.provider, args.region)
    model = args.model or MODELS[args.provider]["gen"]
    with client.messages.stream(
        model=model, max_tokens=32000, system=TR_SYSTEM.format(target=target, who=who),
        messages=[{"role": "user", "content": content}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": TR_SCHEMA}},
    ) as stream:
        msg = stream.get_final_message()
    items = message_json(msg, "quiz translation")["items"]
    errs = check(items, quiz)
    if errs:
        sys.exit("translation rejected, pack unchanged:\n  " + "\n  ".join(errs))
    by = {i["id"]: i for i in items}
    for q in quiz:
        it = by[q["id"]]
        tr = {"question": it["question"].strip(), "options": [o.strip() for o in it["options"]],
              "explanation": it["explanation"].strip()}
        if q.get("imageAlt"):
            tr["imageAlt"] = it["imageAlt"].strip()
        q.setdefault("tr", {})[args.level] = tr
    save(pdir, pack)
    print(f"{args.id}: {len(quiz)} questions now also in {target}; v{pack['version']}, pending review")
    return 0


def translate_glossary(args, pdir, pack, level, who, client):
    glossary = pack.get("glossary", [])
    if args.remove or not glossary:
        for g in glossary:
            (g.get("tr") or {}).pop(args.level, None)
            if g.get("tr") == {}:
                g.pop("tr")
        if args.remove:
            save(pdir, pack, "glossary translation removed")
            print(f"removed the {args.level} glossary from {args.id}")
        return 0
    src = REVIEW / args.id / f"extract-{args.level}.txt"
    textbook = src.read_text(encoding="utf-8")[:60000] if src.is_file() else ""
    target = f"{level['label']} ({level['lang']})"
    entries = [{"n": n, "term": g["term"], "meaning": g["meaning"]} for n, g in enumerate(glossary)]
    content = (f"Glossary language: {pack['lang']}. Translate into {target}.\n"
               + (f"<textbook>\n{textbook}\n</textbook>\n" if textbook else "")
               + f"<glossary>\n{json.dumps(entries, ensure_ascii=False, indent=1)}\n</glossary>")
    client = client or make_client(args.provider, args.region)
    with client.messages.stream(
        model=args.model or MODELS[args.provider]["gen"], max_tokens=16000, system=GL_SYSTEM.format(target=target, who=who),
        messages=[{"role": "user", "content": content}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": GL_SCHEMA}},
    ) as stream:
        msg = stream.get_final_message()
    items = message_json(msg, "glossary translation")["items"]
    errs = check_glossary(items, glossary)
    if errs:
        sys.exit("translation rejected, pack unchanged:\n  " + "\n  ".join(errs))
    by = {i["n"]: i for i in items}
    for n, g in enumerate(glossary):
        g.setdefault("tr", {})[args.level] = {"term": by[n]["term"].strip(), "meaning": by[n]["meaning"].strip()}
    save(pdir, pack, "glossary translation added; check it in the app")
    print(f"{args.id}: {len(glossary)} glossary words now also in {target}; v{pack['version']}, pending review")
    return 0


if __name__ == "__main__":
    sys.exit(main())
