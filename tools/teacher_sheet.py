#!/usr/bin/env python3
"""A chapter pack as an Excel workbook a teacher can edit, and the edits back into the pack.

    .venv/bin/python tools/teacher_sheet.py export <id>            # → review/<id>/<id>-teacher.xlsx
    .venv/bin/python tools/teacher_sheet.py import <id> <file.xlsx>  # edits → packs/<id>/pack.json (pending review)

The workbook opens in Excel, LibreOffice or Google Sheets. One sheet each for the chapter text (one column per
reading level), the test, the difficult words and the formulas' read-aloud words. Next to every row are the
automatic checks from review/<id>/report.json (fact check, long easy-Hindi sentences, text that doesn't match the
book) and a column for the teacher's notes. Only the white cells can be changed; the sheets are protected (no
password) so ids and row order stay intact.

import checks every edited cell before anything is written: nothing required left empty, formula marks {{f:…}}
kept, the correct option a number from 1 to the number of options. Then it bumps the version, sets the pack back to
pending review, keeps a copy of the old pack in review/<id>/ and lists every change and note in
review/<id>/sheet-changes-v<N>.md. Approve with tools/approve_pack.py as usual.
"""
import argparse
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image as XLImage
from PIL import Image
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
PACKS, REVIEW = ROOT / "packs", ROOT / "review"
sys.path.insert(0, str(Path(__file__).resolve().parent))

FORMULA = re.compile(r"\{\{f:[^}]*\}\}")
KEY_ROW, HEAD_ROW, FIRST = 1, 2, 3  # row 1: hidden machine keys; row 2: headings; data from row 3
GREY = PatternFill("solid", fgColor="EEEEEE")
CHECK = PatternFill("solid", fgColor="FFF2CC")
WRAP = Alignment(wrap_text=True, vertical="top")
SHEETS = {"chapter": "अध्याय Chapter", "test": "टेस्ट Test", "words": "कठिन शब्द Words", "formulas": "सूत्र Formulas"}
PART = {"title": "अध्याय का नाम\nChapter name", "heading": "शीर्षक\nHeading", "text": "पाठ\nText",
        "example": "उदाहरण\nExample", "imageAlt": "चित्र का विवरण\nPicture description"}


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def level_ids(pack):
    return [lvl["id"] for lvl in pack["levels"]]


def level_label(pack, lid):
    return next(lvl["label"] for lvl in pack["levels"] if lvl["id"] == lid)


# ---------------------------------------------------------------- checks from the report
def checks_by_row(pack, report):
    """{row id: [check text]}; row ids as used in the sheets. Checks with no row go under "other"."""
    out = {}
    add = lambda rid, msg: out.setdefault(rid, []).append(msg)
    levels = level_ids(pack)
    glossary = {g["term"]: f"g{i + 1}" for i, g in enumerate(pack.get("glossary", []))}
    for f in report.get("fact_check") or []:
        if f.get("verdict") == "supported":
            continue
        where, unit = f.get("where", ""), f.get("unit", "")
        msg = f"AI fact check ({f.get('verdict', '').replace('_', ' ')}): “{f.get('text', '')[:160]}” — {f.get('note', '')}"
        if m := re.match(r"quiz (q\d+)", where):
            add(m.group(1), msg)
        elif m := re.match(r"formulas? (f\w+)", where):
            add(f"formula.{m.group(1)}", msg)
        elif unit == "glossary" or where == "glossary":
            rid = next((r for t, r in glossary.items() if t in f.get("text", "")), "other")
            add(rid, msg)
        elif where == "example":
            add(f"{unit}.example", msg)
        elif where in levels:
            add(f"{unit}.text", f"[{level_label(pack, where)}] {msg}")
        else:
            add("other", msg)
    local = report.get("local") or {}
    for s in local.get("long_easy_sentences", []):
        add(f"{s['section']}.text", f"आसान हिंदी: वाक्य लंबा है ({s['words']} शब्द) / long easy sentence: “{s['text']}”")
    for lvl, per in (local.get("source_match") or {}).items():
        for sid, v in per.items():
            if v < 0.8:
                add(f"{sid}.text", f"[{level_label(pack, lvl)}] only {v:.0%} of the sentences are found word for word in the "
                                   "book; please compare with the textbook")
    for p in local.get("problems", []):
        add("other", p)
    return out


# ---------------------------------------------------------------- export
def put(ws, row, col, value, editable=False, fill=None):
    c = ws.cell(row=row, column=col, value=value if value is not None else "")
    if isinstance(value, str):
        c.data_type = "s"  # text that starts with "=" stays text, never a formula
    c.alignment = WRAP
    c.number_format = "@"
    c.protection = Protection(locked=not editable)
    if fill:
        c.fill = fill
    elif not editable:
        c.fill = GREY
    return c


def new_sheet(wb, title, cols):
    """cols: [(key, heading, width, editable)]. Returns the sheet; key row hidden, headings frozen."""
    ws = wb.create_sheet(title)
    for j, (key, head, width, _) in enumerate(cols, 1):
        ws.cell(row=KEY_ROW, column=j, value=key)
        h = ws.cell(row=HEAD_ROW, column=j, value=head)
        h.font, h.alignment, h.fill = Font(bold=True), WRAP, GREY
        ws.column_dimensions[h.column_letter].width = width
    ws.row_dimensions[KEY_ROW].hidden = True
    ws.column_dimensions["A"].hidden = True  # row ids
    ws.freeze_panes = ws.cell(row=FIRST, column=3)
    ws.protection.sheet = True
    for k in ("formatColumns", "formatRows", "formatCells"):
        setattr(ws.protection, k, False)  # allowed: resizing, so long text can be read
    return ws


THUMB = (210, 160)  # px; the picture column is 30 characters wide (about 215 px)


def add_picture(ws, r, j, file: Path):
    """A small copy of the figure in cell (r, j); the row is made tall enough for it."""
    with Image.open(file) as im:
        im = im.convert("RGB")
        im.thumbnail(THUMB)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        w, h = im.size
    pic = XLImage(buf)
    pic.width, pic.height = w, h
    ws.add_image(pic, ws.cell(row=r, column=j).coordinate)
    ws.row_dimensions[r].height = max(ws.row_dimensions[r].height or 15, h * 0.75 + 6)  # points


def fill_rows(ws, cols, rows, checks, pdir=None):
    """rows: [(row id, {key: value})]; the checks, notes and picture columns are filled here."""
    for i, (rid, vals) in enumerate(rows):
        r = FIRST + i
        for j, (key, _, _, editable) in enumerate(cols, 1):
            if key == "id":
                put(ws, r, j, rid)
            elif key == "picture":
                put(ws, r, j, "")
                img = vals.get("_img") and pdir / vals["_img"]
                if img and img.is_file():
                    add_picture(ws, r, j, img)
            elif key == "checks":
                msgs = checks.get(rid, [])
                put(ws, r, j, "\n\n".join(msgs), fill=CHECK if msgs else None)
            else:
                put(ws, r, j, vals.get(key, ""), editable=editable and key in vals or key == "notes")


def export(pack_id, out=None):
    pdir = PACKS / pack_id
    pack = json.loads((pdir / "pack.json").read_text(encoding="utf-8"))
    rp = REVIEW / pack_id / "report.json"
    report = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    checks = checks_by_row(pack, report)
    levels = level_ids(pack)
    wb = Workbook()
    readme = wb.active
    readme.title = "पढ़ें Read me"

    # chapter: one row per heading / text / example / picture description, one column per reading level
    cols = [("id", "id", 8, False), ("section", "अनुभाग\nSection", 9, False), ("part", "क्या है\nPart", 14, False)]
    if any(s.get("image") for s in pack["sections"]):
        cols.append(("picture", "चित्र\nPicture", 30, False))
    cols += [(f"lvl:{l}", level_label(pack, l), 60, True) for l in levels]
    cols += [("checks", "जाँच (अपने-आप)\nAutomatic checks", 45, False), ("notes", "आपकी टिप्पणी\nYour notes", 30, True)]
    rows = [("title", {"section": "—", "part": PART["title"],
                       **{f"lvl:{l}": (pack.get("titles") or {}).get(l) or pack["title"] for l in levels}})]
    for n, s in enumerate(pack["sections"], 1):
        for part in ("heading", "text", "example", "imageAlt"):
            if part in s:
                label = PART[part] + (f"\n({s['image']})" if part == "imageAlt" and s.get("image") else "")
                rows.append((f"{s['id']}.{part}", {"section": str(n), "part": label,
                                                    **({"_img": s["image"]} if part == "imageAlt" else {}),
                                                    **{f"lvl:{l}": s[part].get(l, "") for l in levels}}))
    ws = new_sheet(wb, SHEETS["chapter"], cols)
    fill_rows(ws, cols, rows, checks, pdir)

    # test: one row per question; the correct option is a number 1-4
    nopt = max(len(q["options"]) for q in pack["quiz"])
    trs = sorted({k for q in pack["quiz"] for k in (q.get("tr") or {})})
    has_img = any(q.get("image") for q in pack["quiz"])
    qlang = next((lvl["label"] for lvl in pack["levels"] if lvl["lang"] == pack.get("quizLang", pack["lang"])), "")
    cols = [("id", "id", 6, False), ("no", "प्रश्न\nNo.", 7, False)]
    if has_img:
        cols.append(("picture", "चित्र\nPicture", 30, False))
    cols.append(("q:question", f"प्रश्न Question\n({qlang})", 45, True))
    cols += [(f"q:opt{k + 1}", f"विकल्प {k + 1}\nOption {k + 1}", 25, True) for k in range(nopt)]
    cols += [("q:answer", "सही विकल्प (1–4)\nCorrect option", 11, True), ("q:explanation", "समझाइए\nExplanation", 40, True)]
    if has_img:
        cols.append(("q:imageAlt", PART["imageAlt"], 40, True))
    for t in trs:
        lab = level_label(pack, t)
        cols += [(f"tr:{t}:question", f"Question\n({lab}, AI translation)", 40, True)]
        cols += [(f"tr:{t}:opt{k + 1}", f"Option {k + 1}\n({lab})", 22, True) for k in range(nopt)]
        cols += [(f"tr:{t}:explanation", f"Explanation\n({lab})", 35, True)]
        if has_img:
            cols.append((f"tr:{t}:imageAlt", f"Picture description\n({lab})", 35, True))
    cols += [("checks", "जाँच (अपने-आप)\nAutomatic checks", 45, False), ("notes", "आपकी टिप्पणी\nYour notes", 30, True)]
    rows = []
    for n, q in enumerate(pack["quiz"], 1):
        v = {"no": str(n) + (f"\n({q['image']})" if q.get("image") else ""), "q:question": q["question"],
             "q:answer": str(q["answer"] + 1), "q:explanation": q.get("explanation", "")}
        v.update({f"q:opt{k + 1}": o for k, o in enumerate(q["options"])})
        if q.get("image"):
            v["q:imageAlt"], v["_img"] = q.get("imageAlt", ""), q["image"]
        for t, tq in (q.get("tr") or {}).items():
            v[f"tr:{t}:question"], v[f"tr:{t}:explanation"] = tq.get("question", ""), tq.get("explanation", "")
            v.update({f"tr:{t}:opt{k + 1}": o for k, o in enumerate(tq.get("options", []))})
            if q.get("image"):
                v[f"tr:{t}:imageAlt"] = tq.get("imageAlt", "")
        rows.append((q["id"], v))
    ws = new_sheet(wb, SHEETS["test"], cols)
    fill_rows(ws, cols, rows, checks, pdir)
    ans = [c for c, (k, *_rest) in enumerate(cols, 1) if k == "q:answer"][0]
    dv = DataValidation(type="list", formula1='"' + ",".join(str(k + 1) for k in range(nopt)) + '"', allow_blank=False,
                        showErrorMessage=True, errorTitle="सही विकल्प", error=f"1 से {nopt} तक कोई एक संख्या / a number 1–{nopt}")
    ws.add_data_validation(dv)
    dv.add(f"{ws.cell(row=FIRST, column=ans).coordinate}:{ws.cell(row=FIRST + len(rows) - 1, column=ans).coordinate}")

    # difficult words
    gl = pack.get("glossary", [])
    if gl:
        trs = sorted({k for g in gl for k in (g.get("tr") or {})})
        cols = [("id", "id", 6, False), ("no", "No.", 6, False), ("g:term", "शब्द\nWord", 25, True),
                ("g:meaning", "अर्थ\nMeaning", 50, True)]
        for t in trs:
            lab = level_label(pack, t)
            cols += [(f"tr:{t}:term", f"Word\n({lab})", 22, True), (f"tr:{t}:meaning", f"Meaning\n({lab})", 45, True)]
        cols += [("checks", "जाँच (अपने-आप)\nAutomatic checks", 45, False), ("notes", "आपकी टिप्पणी\nYour notes", 30, True)]
        rows = []
        for n, g in enumerate(gl, 1):
            v = {"no": str(n), "g:term": g["term"], "g:meaning": g["meaning"]}
            for t, tg in (g.get("tr") or {}).items():
                v[f"tr:{t}:term"], v[f"tr:{t}:meaning"] = tg.get("term", ""), tg.get("meaning", "")
            rows.append((f"g{n}", v))
        ws = new_sheet(wb, SHEETS["words"], cols)
        fill_rows(ws, cols, rows, checks)

    # formulas: only the read-aloud words (the drawing itself is MathML, made by the tools)
    fm = pack.get("formulas") or {}
    if fm:
        cols = [("id", "id", 6, False), ("mark", "निशान\nMark in text", 12, False), ("shown", "सूत्र\nFormula", 25, False)]
        cols += [(f"lvl:{l}", f"बोलकर पढ़ने के शब्द\nRead aloud as ({level_label(pack, l)})", 40, True) for l in levels]
        cols += [("checks", "जाँच (अपने-आप)\nAutomatic checks", 45, False), ("notes", "आपकी टिप्पणी\nYour notes", 30, True)]
        rows = [(f"formula.{fid}", {"mark": f"{{{{f:{fid}}}}}", "shown": " ".join(re.sub(r"<[^>]+>", " ", f["mathml"]).split()),
                                    **{f"lvl:{l}": f["speech"][l] for l in levels if l in f.get("speech", {})}})
                for fid, f in fm.items()]
        ws = new_sheet(wb, SHEETS["formulas"], cols)
        fill_rows(ws, cols, rows, checks)

    other = checks.get("other", [])
    lines = [
        (f"{pack.get('titles', {}).get('english') or pack['title']} — version {pack['version']}", True),
        ("", False),
        ("कैसे बदलें", True),
        ("• सिर्फ़ सफ़ेद खानों में लिखें। स्लेटी खाने (अनुभाग, जाँच) बदले नहीं जा सकते।", False),
        ("• पीले खाने में अपने-आप हुई जाँच है: इन पंक्तियों को ध्यान से देखें और पाठ्यपुस्तक से मिलाएँ।", False),
        ("• {{f:f1}} जैसे निशान सूत्र हैं: इन्हें मिटाएँ या बदलें नहीं। सूत्र बोलकर कैसे पढ़ा जाए, यह 'सूत्र' शीट में बदलें।", False),
        ("• टेस्ट में 'सही विकल्प' 1 से 4 तक की संख्या है। विकल्पों का क्रम न बदलें; अंग्रेज़ी विकल्प भी इसी क्रम में हैं।", False),
        ("• चित्र उसके विवरण के पास दिखाया गया है: देखें कि विवरण चित्र से मेल खाता है।", False),
        ("• कुछ बताना हो तो 'आपकी टिप्पणी' में लिखें।", False),
        ("• काम पूरा होने पर फ़ाइल सेव करें (.xlsx) और वापस भेजें।", False),
        ("", False),
        ("How to edit", True),
        ("• Write only in the white cells. Grey cells (section, checks) can't be changed.", False),
        ("• Yellow cells are automatic checks: read those rows carefully and compare with the textbook.", False),
        ("• Marks like {{f:f1}} are formulas: don't delete or change them. Change how a formula is read aloud in the "
         "Formulas sheet.", False),
        ("• In the test, 'Correct option' is a number from 1 to 4. Don't reorder options; the English options are in the "
         "same order.", False),
        ("• Anything to tell us goes in 'Your notes'.", False),
        ("• When done, save the file (.xlsx) and send it back.", False),
        ("• Pictures are shown next to their description: check that the description matches the picture.", False),
    ]
    if other:
        lines += [("", False), ("अन्य जाँच / Other checks", True)] + [(f"• {o}", False) for o in other]
    for i, (text, bold) in enumerate(lines, 1):
        c = readme.cell(row=i, column=1, value=text)
        c.font, c.alignment = Font(bold=bold, size=13 if bold else 12), Alignment(wrap_text=True, vertical="top")
    readme.column_dimensions["A"].width = 110

    out = Path(out) if out else REVIEW / pack_id / f"{pack_id}-teacher.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"wrote {rel(out)}  "
          f"({len(pack['sections'])} sections, {len(pack['quiz'])} questions, {sum(map(len, checks.values()))} checks)")
    return out


# ---------------------------------------------------------------- import
def text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).replace("\r\n", "\n").replace("\r", "\n").strip()


def read_sheet(wb, name):
    """[(excel row, row id, {key: text})] for a sheet made by export, or [] if the sheet isn't there."""
    if name not in wb.sheetnames:
        return []
    ws = wb[name]
    keys = [c.value for c in ws[KEY_ROW]]
    rows = []
    for r in range(FIRST, ws.max_row + 1):
        vals = {k: text(ws.cell(row=r, column=j).value) for j, k in enumerate(keys, 1) if k}
        if vals.get("id"):
            rows.append((r, vals["id"], vals))
    return rows


def import_sheet(pack_id, path):
    import build_pack
    pdir = PACKS / pack_id
    pack = json.loads((pdir / "pack.json").read_text(encoding="utf-8"))
    old = json.loads(json.dumps(pack))
    wb = load_workbook(path)
    levels = level_ids(pack)
    changes, notes, errors = [], [], []

    def setv(where, obj, key, new, sheet, r, required=True):
        cur = obj.get(key, "")
        if new == cur:
            return
        if required and not new:
            errors.append(f"{sheet}, row {r}: {where} is empty")
            return
        if sorted(FORMULA.findall(new)) != sorted(FORMULA.findall(cur)):
            errors.append(f"{sheet}, row {r}: {where}: the formula marks {{{{f:…}}}} were changed or removed "
                          f"(before: {FORMULA.findall(cur) or 'none'}, now: {FORMULA.findall(new) or 'none'})")
            return
        changes.append((sheet, where, cur, new))
        obj[key] = new

    def note(sheet, rid, vals):
        if vals.get("notes"):
            notes.append(f"{sheet} {rid}: {vals['notes']}")

    sheet = SHEETS["chapter"]
    secs = {s["id"]: s for s in pack["sections"]}
    for r, rid, vals in read_sheet(wb, sheet):
        note(sheet, rid, vals)
        for l in levels:
            if f"lvl:{l}" not in vals:
                continue
            new = vals[f"lvl:{l}"]
            if rid == "title":  # the sheet shows the main title where a level has no title of its own
                shown = (old.get("titles") or {}).get(l) or old["title"]
                if new == shown:
                    continue
                if not new:
                    errors.append(f"{sheet}, row {r}: chapter name ({l}) is empty")
                    continue
                changes.append((sheet, f"chapter name ({l})", shown, new))
                pack.setdefault("titles", {})[l] = new
                if shown == old["title"] and (old.get("titles") or {}).get(l) == old["title"]:
                    pack["title"] = new  # the main title is this level's title
                continue
            sid, part = rid.split(".", 1)
            s = secs.get(sid)
            if s is None or part not in s:
                errors.append(f"{sheet}, row {r}: unknown row {rid}")
                break
            setv(f"{sid} {part} ({l})", s[part], l, new, sheet, r, required=part in ("heading", "text"))

    sheet = SHEETS["test"]
    quiz = {q["id"]: q for q in pack["quiz"]}
    for r, rid, vals in read_sheet(wb, sheet):
        note(sheet, rid, vals)
        q = quiz.get(rid)
        if q is None:
            errors.append(f"{sheet}, row {r}: unknown question {rid}")
            continue
        setv(f"{rid} question", q, "question", vals.get("q:question", q["question"]), sheet, r)
        for k in range(len(q["options"])):
            opts = dict(enumerate(q["options"]))
            setv(f"{rid} option {k + 1}", opts, k, vals.get(f"q:opt{k + 1}", q["options"][k]), sheet, r)
            q["options"][k] = opts[k]
        if "q:explanation" in vals:
            setv(f"{rid} explanation", q, "explanation", vals["q:explanation"], sheet, r, required=False)
        if q.get("image") and "q:imageAlt" in vals:
            setv(f"{rid} picture description", q, "imageAlt", vals["q:imageAlt"], sheet, r)
        a = vals.get("q:answer", "")
        if not re.fullmatch(r"\d+", a) or not 1 <= int(a) <= len(q["options"]):
            errors.append(f"{sheet}, row {r}: {rid} correct option must be a number from 1 to {len(q['options'])} (is “{a}”)")
        elif int(a) - 1 != q["answer"]:
            changes.append((sheet, f"{rid} correct option", str(q["answer"] + 1), a))
            q["answer"] = int(a) - 1
        for t, tq in (q.get("tr") or {}).items():
            setv(f"{rid} question ({t})", tq, "question", vals.get(f"tr:{t}:question", tq.get("question", "")), sheet, r)
            for k in range(len(tq.get("options", []))):
                opts = dict(enumerate(tq["options"]))
                setv(f"{rid} option {k + 1} ({t})", opts, k, vals.get(f"tr:{t}:opt{k + 1}", tq["options"][k]), sheet, r)
                tq["options"][k] = opts[k]
            if f"tr:{t}:explanation" in vals:
                setv(f"{rid} explanation ({t})", tq, "explanation", vals[f"tr:{t}:explanation"], sheet, r, required=False)
            if q.get("image") and f"tr:{t}:imageAlt" in vals:
                setv(f"{rid} picture description ({t})", tq, "imageAlt", vals[f"tr:{t}:imageAlt"], sheet, r)

    sheet = SHEETS["words"]
    gl = pack.get("glossary", [])
    for r, rid, vals in read_sheet(wb, sheet):
        note(sheet, rid, vals)
        i = int(rid[1:]) - 1 if re.fullmatch(r"g\d+", rid) else -1
        if not 0 <= i < len(gl):
            errors.append(f"{sheet}, row {r}: unknown word {rid}")
            continue
        g = gl[i]
        setv(f"word {i + 1}", g, "term", vals.get("g:term", g["term"]), sheet, r)
        setv(f"word {i + 1} meaning", g, "meaning", vals.get("g:meaning", g["meaning"]), sheet, r)
        for t, tg in (g.get("tr") or {}).items():
            setv(f"word {i + 1} ({t})", tg, "term", vals.get(f"tr:{t}:term", tg.get("term", "")), sheet, r)
            setv(f"word {i + 1} meaning ({t})", tg, "meaning", vals.get(f"tr:{t}:meaning", tg.get("meaning", "")), sheet, r)

    sheet = SHEETS["formulas"]
    fm = pack.get("formulas") or {}
    for r, rid, vals in read_sheet(wb, sheet):
        note(sheet, rid, vals)
        f = fm.get(rid.removeprefix("formula."))
        if f is None:
            errors.append(f"{sheet}, row {r}: unknown formula {rid}")
            continue
        for l in levels:
            if f"lvl:{l}" in vals and l in f.get("speech", {}):
                setv(f"{rid} read aloud ({l})", f["speech"], l, vals[f"lvl:{l}"], sheet, r)

    if errors:
        print("Not imported; please fix these in the workbook first:\n" + "\n".join(f"  - {e}" for e in errors))
        return 1
    for n in notes:
        print(f"  note: {n}")
    if not changes:
        print("no changes in the workbook" + (" (notes above)" if notes else ""))
        return 0

    rdir = REVIEW / pack_id
    rdir.mkdir(parents=True, exist_ok=True)
    backup = rdir / f"pack-v{old['version']}-before-sheet.json"
    backup.write_text(json.dumps(old, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pack["version"] = old["version"] + 1  # phones that have the chapter are offered the update
    prev = (old.get("review") or {}).get("note", "")
    keep = prev.split(" | ")[0] if prev.startswith("PRIVATE TEST") else ""
    msg = f"edited by a teacher in the workbook ({len(changes)} changes, {dt.date.today().isoformat()})"
    pack["review"] = {"status": "pending", "note": f"{keep} | {msg}" if keep else msg}
    (pdir / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        build_pack.build(pdir)
    except build_pack.PackError as e:
        (pdir / "pack.json").write_text(backup.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Not imported: the edited pack doesn't pass the pack checks ({e}); pack.json left as it was")
        return 1

    short = lambda s: (s[:120] + "…") if len(s) > 120 else s
    md = [f"# Workbook changes: {pack_id} v{old['version']} → v{pack['version']}", "",
          f"From `{Path(path).name}`, {dt.date.today().isoformat()}. Old pack: `{backup.name}`.", ""]
    md += [f"- **{s} — {w}:** “{short(a)}” → “{short(b)}”" for s, w, a, b in changes]
    if notes:
        md += ["", "## Teacher's notes", ""] + [f"- {n}" for n in notes]
    log = rdir / f"sheet-changes-v{pack['version']}.md"
    log.write_text("\n".join(md) + "\n", encoding="utf-8")
    for s, w, a, b in changes:
        print(f"  changed {w}: “{short(a)}” → “{short(b)}”")
    print(f"imported {len(changes)} changes → packs/{pack_id}/pack.json v{pack['version']} (pending review)\n"
          f"  list of changes: {rel(log)}\n"
          f"  next: check the chapter in the app, then tools/approve_pack.py {pack_id} --reviewer <name or role>")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="write the workbook for a teacher")
    e.add_argument("pack")
    e.add_argument("--out", help="where to write the .xlsx (default review/<id>/<id>-teacher.xlsx)")
    i = sub.add_parser("import", help="read a teacher's workbook back into the pack")
    i.add_argument("pack")
    i.add_argument("xlsx")
    args = ap.parse_args(argv)
    if not (PACKS / args.pack / "pack.json").is_file():
        sys.exit(f"no pack {args.pack!r} in packs/")
    if args.cmd == "export":
        export(args.pack, args.out)
        return 0
    return import_sheet(args.pack, args.xlsx)


if __name__ == "__main__":
    sys.exit(main())
