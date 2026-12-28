#!/usr/bin/env python3
"""tools/teacher_sheet.py: export a pack to a workbook, edit it like a teacher would, import it back.
Works on copies in a temporary folder; packs/ and review/ are not touched.

    .venv/bin/python tests/test_teacher_sheet.py
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import teacher_sheet as ts  # noqa: E402

PLAIN = "class7-science-nutrition-in-plants-hi"   # glossary, English test, figures
FORMULAS = "diploma-electrical-ohms-law-hi"      # formulas and fact-check flags


def run(fn, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = fn(*a)
    return rc, out.getvalue()


def cell(ws, rid, key):
    """The cell of row id `rid`, column key `key` (keys are in the hidden first row)."""
    col = [c.value for c in ws[ts.KEY_ROW]].index(key) + 1
    row = next(r for r in range(ts.FIRST, ws.max_row + 1) if ws.cell(row=r, column=1).value == rid)
    return ws.cell(row=row, column=col)


def main():
    failures = []

    def check(cond, what):
        print(("ok   " if cond else "FAIL ") + what)
        if not cond:
            failures.append(what)

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        ts.PACKS, ts.REVIEW = tmp / "packs", tmp / "review"
        for pid in (PLAIN, FORMULAS):
            shutil.copytree(ROOT / "packs" / pid, ts.PACKS / pid)
        pack = lambda pid: json.loads((ts.PACKS / pid / "pack.json").read_text(encoding="utf-8"))
        # a small review report (review/ is private, so the real ones aren't in the public repo)
        s2 = pack(FORMULAS)["sections"][1]
        (ts.REVIEW / FORMULAS).mkdir(parents=True)
        (ts.REVIEW / FORMULAS / "report.json").write_text(json.dumps({
            "fact_check": [{"where": "simple", "unit": s2["id"], "verdict": "not_in_source",
                            "text": s2["text"]["simple"][:40], "note": "test flag"},
                           {"where": "original", "unit": s2["id"], "verdict": "supported", "text": "x", "note": ""}],
            "local": {"long_easy_sentences": [{"section": s2["id"], "words": 18, "text": "a long sentence"}],
                      "source_match": {"english": {s2["id"]: 0.5}}, "problems": []}}), encoding="utf-8")
        before = pack(PLAIN)

        x = run(ts.export, PLAIN)[1]
        path = ts.REVIEW / PLAIN / f"{PLAIN}-teacher.xlsx"
        check(path.is_file() and "wrote" in x, "export writes review/<id>/<id>-teacher.xlsx")
        wb = load_workbook(path)
        check(all(n in wb.sheetnames for n in (ts.SHEETS["chapter"], ts.SHEETS["test"], ts.SHEETS["words"])),
              "chapter, test and words sheets")
        ch, te = wb[ts.SHEETS["chapter"]], wb[ts.SHEETS["test"]]
        s1 = before["sections"][0]
        check(cell(ch, "s1.text", "lvl:simple").value == s1["text"]["simple"], "section text per level")
        check(cell(te, "q1", "q:answer").value == str(before["quiz"][0]["answer"] + 1), "correct option shown as 1-4")
        check(ch.protection.sheet and cell(ch, "s1.text", "section").protection.locked
              and not cell(ch, "s1.text", "lvl:simple").protection.locked, "only text cells can be edited")

        n_fig = sum(bool(s.get("image")) for s in before["sections"])
        check(n_fig > 0 and len(ch._images) == n_fig and len(te._images) == sum(bool(q.get("image")) for q in before["quiz"]),
              "every figure shown in the workbook")
        rc, out = run(ts.import_sheet, PLAIN, path)
        check(rc == 0 and "no changes" in out and pack(PLAIN) == before, "unchanged workbook: pack unchanged")

        # a teacher's edits
        cell(ch, "s1.text", "lvl:simple").value = s1["text"]["simple"] + "\nशिक्षक ने यह वाक्य जोड़ा।"
        cell(ch, "s1.text", "notes").value = "पहला अनुभाग ठीक है।"
        cell(te, "q2", "q:opt1").value = "नया विकल्प"
        cell(te, "q2", "q:answer").value = 4  # typed as a number
        wb[ts.SHEETS["words"]]["C3"].value = before["glossary"][0]["term"] + " (नया)"
        cell(ch, "title", "lvl:english").value = "Nutrition in Plants (edited)"
        wb.save(path)
        rc, out = run(ts.import_sheet, PLAIN, path)
        after = pack(PLAIN)
        check(rc == 0 and after["sections"][0]["text"]["simple"].endswith("\nशिक्षक ने यह वाक्य जोड़ा।"), "edited text imported, line break kept")
        check(after["quiz"][1]["options"][0] == "नया विकल्प" and after["quiz"][1]["answer"] == 3, "option and correct option imported")
        check(after["glossary"][0]["term"].endswith("(नया)"), "glossary word imported")
        check(after["titles"]["english"] == "Nutrition in Plants (edited)" and after["title"] == before["title"],
              "English chapter name changed, main (Hindi) title kept")
        check(after["version"] == before["version"] + 1 and after["review"]["status"] == "pending", "version bumped, back to pending review")
        check(after["sections"][1] == before["sections"][1] and after["quiz"][0] == before["quiz"][0], "nothing else changed")
        log = ts.REVIEW / PLAIN / f"sheet-changes-v{after['version']}.md"
        check(log.is_file() and "पहला अनुभाग ठीक है।" in log.read_text(encoding="utf-8") and "5 changes" in after["review"]["note"],
              "changes and teacher's notes listed")
        check((ts.REVIEW / PLAIN / f"pack-v{before['version']}-before-sheet.json").is_file(), "old pack kept")

        # mistakes are refused and nothing is written
        snapshot = pack(PLAIN)
        wb = load_workbook(path)  # reopened, as a teacher would (openpyxl writes pictures only once per load)
        ch, te = wb[ts.SHEETS["chapter"]], wb[ts.SHEETS["test"]]
        check(len(ch._images) == n_fig, "pictures still there after the workbook was edited and saved")
        cell(te, "q3", "q:answer").value = "5"
        cell(ch, "s2.heading", "lvl:original").value = "   "
        wb.save(path)
        rc, out = run(ts.import_sheet, PLAIN, path)
        check(rc == 1 and "correct option must be a number from 1 to 4" in out and "is empty" in out and pack(PLAIN) == snapshot,
              "bad correct option and empty heading refused; pack unchanged")

        # formulas: the marks must stay; read-aloud words can be changed
        run(ts.export, FORMULAS)
        fpath = ts.REVIEW / FORMULAS / f"{FORMULAS}-teacher.xlsx"
        fb = pack(FORMULAS)
        wb = load_workbook(fpath)
        fs = wb[ts.SHEETS["formulas"]]
        check(cell(fs, "formula.f1", "mark").value == "{{f:f1}}", "formulas sheet lists the marks")
        flags = cell(wb[ts.SHEETS["chapter"]], f"{s2['id']}.text", "checks").value
        check("AI fact check" in flags and "test flag" in flags and "long easy sentence" in flags and "50%" in flags
              and flags.count("AI fact check") == 1, "report's checks shown next to the right text (supported ones left out)")
        sid = next(s["id"] for s in fb["sections"] if "{{f:" in s["text"]["simple"])
        ch = wb[ts.SHEETS["chapter"]]
        c = cell(ch, f"{sid}.text", "lvl:simple")
        c.value = ts.FORMULA.sub("", c.value)
        wb.save(fpath)
        rc, out = run(ts.import_sheet, FORMULAS, fpath)
        check(rc == 1 and "formula marks" in out and pack(FORMULAS) == fb, "removing a formula mark is refused")
        wb = load_workbook(fpath)
        cell(wb[ts.SHEETS["chapter"]], f"{sid}.text", "lvl:simple").value = fb["sections"][[s["id"] for s in fb["sections"]].index(sid)]["text"]["simple"]
        cell(wb[ts.SHEETS["formulas"]], "formula.f1", "lvl:simple").value = "वोल्टेज बराबर करंट गुणा प्रतिरोध"
        wb.save(fpath)
        rc, out = run(ts.import_sheet, FORMULAS, fpath)
        check(rc == 0 and pack(FORMULAS)["formulas"]["f1"]["speech"]["simple"] == "वोल्टेज बराबर करंट गुणा प्रतिरोध",
              "formula read-aloud words imported")

    print("\nall passed" if not failures else f"\n{len(failures)} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
