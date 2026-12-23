#!/usr/bin/env python3
"""Validate content packs, fill in their file list and size, and write packs/index.json.

Run after adding or editing any pack:
    python3 tools/build_pack.py            # all packs under packs/
    python3 tools/build_pack.py <pack-id>  # one pack (index.json still lists all)

A pack is a folder packs/<id>/ containing pack.json plus any audio/images it references.
See README.md for the format.
"""
import json
import re
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
PACKS = ROOT / "packs"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
WARN_BYTES = 8 * 1024 * 1024  # keep each chapter small for low-end phones and costly data


class PackError(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise PackError(msg)


def asset(pack_dir: Path, rel, where: str) -> str:
    need(isinstance(rel, str) and rel, f"{where}: file path required")
    parts = PurePosixPath(rel).parts
    need(not rel.startswith("/") and ".." not in parts and "\\" not in rel and "://" not in rel,
         f"{where}: path must be relative and inside the pack: {rel!r}")
    need((pack_dir / rel).is_file(), f"{where}: file not found: {rel}")
    return rel


def per_level(value, levels, where, required=True):
    """Text fields are a plain string (in the pack language) or {levelId: text}."""
    if isinstance(value, str):
        need(value.strip() or not required, f"{where}: empty")
        return
    need(isinstance(value, dict), f"{where}: must be text or {{level: text}}")
    unknown = set(value) - set(levels)
    need(not unknown, f"{where}: unknown level ids {sorted(unknown)}")
    if required:
        missing = [lvl for lvl in levels if not str(value.get(lvl, "")).strip()]
        need(not missing, f"{where}: missing text for levels {missing}")


MATHML_ELEMENTS = {"math", "mrow", "mi", "mn", "mo", "mtext", "mspace", "mfrac", "msqrt", "mroot", "msub", "msup",
                   "msubsup", "munder", "mover", "munderover", "mtable", "mtr", "mtd", "mstyle", "mpadded", "mphantom"}
MATHML_ATTRS = {"display", "mathvariant", "stretchy", "fence", "separator", "lspace", "rspace", "linethickness",
                "columnalign", "displaystyle", "scriptlevel", "xmlns"}
FORMULA_REF = re.compile(r"\{\{f:([A-Za-z0-9_-]+)\}\}")


def mathml_problem(markup: str):
    """None if markup is one <math> element using only the allowed elements and attributes (the app checks again)."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(markup)
    except ET.ParseError as e:
        return f"not well-formed MathML ({e})"
    local = lambda tag: tag.split("}")[-1]  # noqa: E731
    if local(root.tag) != "math":
        return "must be one <math> element"
    for el in root.iter():
        if local(el.tag) not in MATHML_ELEMENTS:
            return f"element <{local(el.tag)}> is not allowed"
        bad = [k for k in el.attrib if local(k) not in MATHML_ATTRS]
        if bad:
            return f"attribute {bad[0]!r} is not allowed"
    return None


def validate(pack_dir: Path):
    meta = pack_dir / "pack.json"
    need(meta.is_file(), "pack.json missing")
    try:
        p = json.loads(meta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PackError(f"pack.json is not valid JSON: {e}") from e

    need(p.get("schema") == 1, "schema must be 1")
    need(p.get("id") == pack_dir.name, f"id must equal the folder name {pack_dir.name!r}")
    need(ID_RE.match(p["id"]), "id: lowercase letters, digits and hyphens only")
    need(isinstance(p.get("version"), int) and p["version"] >= 1, "version must be an integer >= 1 (bump it on every change)")
    for k in ("title", "lang"):
        need(isinstance(p.get(k), str) and p[k].strip(), f"{k} required")

    need(p.get("private") in (None, True, False), "private must be true or false")  # true: never in a QR code
    levels = p.get("levels")
    need(isinstance(levels, list) and levels, "levels required")
    ids = []
    for i, lvl in enumerate(levels):
        need(isinstance(lvl, dict) and all(lvl.get(k) for k in ("id", "label", "lang")), f"levels[{i}] needs id, label, lang")
        need(lvl.get("source") in (None, "textbook", "translation", "simplified"),
             f"levels[{i}].source must be textbook, translation or simplified")
        ids.append(lvl["id"])
    need(len(set(ids)) == len(ids), "level ids must be unique")
    need(p.get("defaultLevel", ids[0]) in ids, "defaultLevel must be one of the level ids")

    for k in ("titles", "subjects"):  # optional: per reading level
        if k in p:
            per_level(p[k], ids, k, required=False)
    assets = set()
    sections = p.get("sections")
    need(isinstance(sections, list) and sections, "sections required")
    seen = set()
    for i, s in enumerate(sections):
        w = f"sections[{i}]"
        need(isinstance(s, dict) and s.get("id") and s["id"] not in seen, f"{w}: unique id required")
        seen.add(s["id"])
        per_level(s.get("heading"), ids, f"{w}.heading")
        per_level(s.get("text"), ids, f"{w}.text")
        if "example" in s:
            per_level(s["example"], ids, f"{w}.example", required=False)
        if "audio" in s:
            need(isinstance(s["audio"], dict), f"{w}.audio must be {{level: file}}")
            for lvl, rel in s["audio"].items():
                need(lvl in ids, f"{w}.audio: unknown level {lvl!r}")
                assets.add(asset(pack_dir, rel, f"{w}.audio.{lvl}"))
        if "image" in s:
            assets.add(asset(pack_dir, s["image"], f"{w}.image"))
            per_level(s.get("imageAlt"), ids, f"{w}.imageAlt (needed for screen readers)")

    for i, g in enumerate(p.get("glossary", [])):
        need(isinstance(g, dict) and g.get("term") and g.get("meaning"), f"glossary[{i}] needs term and meaning")
        for lv, tr in (g.get("tr") or {}).items():  # the glossary in another reading level's language
            need(lv in ids, f"glossary[{i}].tr: unknown level {lv!r}")
            need(isinstance(tr, dict) and tr.get("term") and tr.get("meaning"), f"glossary[{i}].tr.{lv} needs term and meaning")

    quiz = p.get("quiz", [])
    need(isinstance(quiz, list), "quiz must be a list")
    for i, q in enumerate(quiz):
        w = f"quiz[{i}]"
        need(isinstance(q, dict) and q.get("id") and q.get("question"), f"{w}: id and question required")
        opts = q.get("options")
        need(isinstance(opts, list) and len(opts) >= 2 and all(isinstance(o, str) and o for o in opts), f"{w}: 2+ text options required")
        need(isinstance(q.get("answer"), int) and 0 <= q["answer"] < len(opts), f"{w}: answer must be an option index (0-based)")
        for lvl, tr in (q.get("tr") or {}).items():  # the same question in another reading level's language
            need(lvl in ids, f"{w}.tr: unknown level {lvl!r}")
            need(isinstance(tr, dict) and isinstance(tr.get("question"), str) and tr["question"].strip(), f"{w}.tr.{lvl}: question required")
            need(isinstance(tr.get("options"), list) and len(tr["options"]) == len(opts) and all(isinstance(o, str) and o for o in tr["options"]),
                 f"{w}.tr.{lvl}: same number of options, in the same order")
            need("image" not in q or (isinstance(tr.get("imageAlt"), str) and tr["imageAlt"].strip()), f"{w}.tr.{lvl}.imageAlt required")
        if "image" in q:  # a figure shown with the question; its alt text is read aloud, so it is required
            assets.add(asset(pack_dir, q["image"], f"{w}.image"))
            need(isinstance(q.get("imageAlt"), str) and q["imageAlt"].strip(), f"{w}.imageAlt (needed for screen readers and 🔊)")
    formulas = p.get("formulas") or {}
    need(isinstance(formulas, dict), "formulas must be {id: {mathml, speech}}")
    for fid, f in formulas.items():
        need(re.fullmatch(r"[A-Za-z0-9_-]+", fid), f"formulas: bad id {fid!r}")
        need(isinstance(f, dict) and isinstance(f.get("mathml"), str), f"formulas.{fid}: mathml required")
        err = mathml_problem(f["mathml"])
        need(not err, f"formulas.{fid}: {err}")
        per_level(f.get("speech"), ids, f"formulas.{fid}.speech (read aloud)")
    rest = json.dumps({k: v for k, v in p.items() if k != "formulas"}, ensure_ascii=False)
    missing = sorted(set(FORMULA_REF.findall(rest)) - set(formulas))
    need(not missing, f"formula placeholders without a definition: {missing}")
    qids = [q["id"] for q in quiz]
    need(len(set(qids)) == len(qids), "quiz ids must be unique")
    return p, sorted(assets)


def build(pack_dir: Path) -> dict:
    p, assets = validate(pack_dir)
    on_disk = {f.relative_to(pack_dir).as_posix() for f in pack_dir.rglob("*") if f.is_file()} - {"pack.json"}
    for extra in sorted(on_disk - set(assets)):
        print(f"  warning: {pack_dir.name}/{extra} is not referenced and will not be downloaded")

    asset_bytes = sum((pack_dir / a).stat().st_size for a in assets)
    p["files"] = assets
    p["bytes"] = 0
    for _ in range(3):  # bytes includes pack.json itself; settle the number
        text = json.dumps(p, ensure_ascii=False, indent=2) + "\n"
        p["bytes"] = asset_bytes + len(text.encode("utf-8"))
    (pack_dir / "pack.json").write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    status = (p.get("review") or {}).get("status")
    if status and status != "approved":
        print(f"  warning: {p['id']} is {status} teacher review; make_qr.py will skip it until tools/approve_pack.py is run")
    if p["bytes"] > WARN_BYTES:
        print(f"  warning: {p['id']} is {p['bytes'] / 1048576:.1f} MB; aim for under {WARN_BYTES // 1048576} MB per chapter")
    return p


def main(argv):
    dirs = sorted(d for d in PACKS.iterdir() if d.is_dir())
    wanted = set(argv)
    unknown = wanted - {d.name for d in dirs}
    if unknown:
        sys.exit(f"no such pack: {', '.join(sorted(unknown))}")

    index, failed = [], False
    for d in dirs:
        try:
            if not wanted or d.name in wanted:
                p = build(d)
                print(f"ok  {p['id']}  v{p['version']}  {len(p['sections'])} sections, "
                      f"{len(p.get('quiz', []))} questions, {len(p['files'])} files, {p['bytes'] / 1024:.0f} KB")
            else:
                p, _ = validate(d)
            entry = {k: p.get(k) for k in ("id", "title", "subject", "grade", "lang", "version", "bytes")}
            # titles in every reading level's language, so the library can list chapters in the app language
            entry.update({k: p[k] for k in ("titles", "subjects", "audience", "private") if p.get(k)})
            entry["levels"] = [{k: lv[k] for k in ("id", "lang", "source") if k in lv} for lv in p["levels"]]
            if p.get("review"):
                entry["review"] = p["review"].get("status")
            index.append(entry)
        except PackError as e:
            failed = True
            print(f"ERR {d.name}: {e}")

    (PACKS / "index.json").write_text(json.dumps({"packs": index}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote packs/index.json ({len(index)} packs)")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
