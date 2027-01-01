#!/usr/bin/env python3
"""Copy the public app into site/ for a static host (e.g. GitHub Pages).

Copies the app shell, the chosen packs and the source for reviewers (tools/, tests/, README, the all-chapters QR code),
and for each published chapter its teacher workbooks: review/<id>/<id>-teacher.xlsx and the returned copies in
reviewed/ (they hold the same text as the published pack), plus review/<id>/report.md (the fact-check summary) when
it is for the published version. Never copied: PDFs, the rest of review/ (textbook extracts, report.json, figure
files), the localhost QR codes or dev notes.
Private packs are always left out, and pending packs are refused unless --allow-draft.

    .venv/bin/python tools/build_site.py                 # every public, approved pack
    .venv/bin/python tools/build_site.py --exclude <pack-id> --allow-draft
    .venv/bin/python tools/build_site.py --chapter-qr <pack-id>   # also that chapter's own QR code from qr-public/
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHELL = ["index.html", "app.js", "styles.css", "sw.js", "manifest.webmanifest", "icons", "voice"]
# Source for reviewers (the repo is public): the pack pipeline, tests, docs and the printable QR codes.
# Never: review/ (textbook extracts), Test_PDFs/, qr/ (localhost codes), private or left-out packs, dev notes.
SOURCE = ["README.md", "requirements.txt", "requirements-genai.txt", "tools", "tests", ".gitignore"]


def newest_all_chapters_qr():
    """The newest all-chapters QR code in qr-public/ and its sheet (make_qr.py numbers new ones -2, -3, …)."""
    num = lambda f: int(m.group(1)) if (m := re.search(r"-(\d+)$", f.stem)) else 1
    svgs = sorted((ROOT / "qr-public").glob("all-chapters*.svg"), key=num)
    if not svgs:
        return []
    n = num(svgs[-1])
    sheet = ROOT / "qr-public" / f"sheet-all-chapters{'' if n == 1 else f'-{n}'}.html"
    return [f"qr-public/{svgs[-1].name}"] + ([f"qr-public/{sheet.name}"] if sheet.exists() else [])
SKIP = shutil.ignore_patterns("node_modules", "__pycache__", "*.pyc")


def review_files(pid, version):
    """One chapter's files for reviewers: the teacher workbooks (the one sent out and the ones that came back,
    teacher_sheet.py) and the fact-check summary report.md, but only if it checks this version of the pack (an older
    report would show numbers for text that is no longer published; re-run generate_pack.py --recheck)."""
    sent = ROOT / "review" / pid / f"{pid}-teacher.xlsx"
    back = sorted((ROOT / "reviewed").glob(f"{pid}-teacher*.xlsx")) if (ROOT / "reviewed").is_dir() else []
    report = ROOT / "review" / pid / "report.md"
    current = report.is_file() and report.read_text(encoding="utf-8").startswith(f"# Review: {pid} (v{version})\n")
    return [p.relative_to(ROOT).as_posix() for p in ([sent] if sent.is_file() else []) + back + ([report] if current else [])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="site", help="output folder (default: site/)")
    ap.add_argument("--only", nargs="*", help="pack ids to include (default: all public ones)")
    ap.add_argument("--exclude", nargs="*", default=[], help="pack ids to leave out")
    ap.add_argument("--allow-draft", action="store_true", help="also publish packs still pending review")
    ap.add_argument("--no-source", action="store_true", help="app only: leave out tools/, tests/, README and the QR code")
    ap.add_argument("--chapter-qr", nargs="*", default=[],
                    help="also publish these chapters' own QR codes: qr-public/<id>.svg and qr-public/sheet-<id>.html")
    a = ap.parse_args()

    index = json.loads((ROOT / "packs/index.json").read_text(encoding="utf-8"))
    known = {p["id"] for p in index["packs"]}
    for pid in (a.only or []) + a.exclude:
        if pid not in known:
            sys.exit(f"no such pack in packs/index.json: {pid} (run tools/build_pack.py first)")

    chosen, skipped = [], []
    for p in index["packs"]:
        pid = p["id"]
        if (a.only and pid not in a.only) or pid in a.exclude:
            skipped.append((pid, "left out"))
        elif json.loads((ROOT / "packs" / pid / "pack.json").read_text(encoding="utf-8")).get("private"):
            skipped.append((pid, "private, never published"))
        elif p.get("review") != "approved" and not a.allow_draft:
            skipped.append((pid, "pending review (use --allow-draft)"))
        else:
            chosen.append(p)
    if not chosen:
        sys.exit("no packs to publish")
    chapter_qr = []
    for pid in a.chapter_qr:
        if pid not in {p["id"] for p in chosen}:
            sys.exit(f"--chapter-qr {pid}: that chapter isn't being published")
        if not (ROOT / "qr-public" / f"{pid}.svg").is_file():
            sys.exit(f"--chapter-qr {pid}: no qr-public/{pid}.svg (make it with tools/make_qr.py --out qr-public {pid})")
        chapter_qr += [f"qr-public/{n}" for n in (f"{pid}.svg", f"sheet-{pid}.html") if (ROOT / "qr-public" / n).is_file()]

    out = (ROOT / a.out).resolve()
    if out == ROOT or ROOT not in out.parents:
        sys.exit(f"--out must be a folder inside the project: {out}")
    if out.exists():
        for child in out.iterdir():  # keep out/.git so the folder can be its own repo
            if child.name == ".git":
                continue
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    out.mkdir(exist_ok=True)

    for f in SHELL + ([] if a.no_source else SOURCE + newest_all_chapters_qr()) + chapter_qr:
        src = ROOT / f
        (out / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, out / f, ignore=SKIP) if src.is_dir() else shutil.copy2(src, out / f)
    (out / "packs").mkdir()
    for p in chosen:
        shutil.copytree(ROOT / "packs" / p["id"], out / "packs" / p["id"])
        for f in [] if a.no_source else review_files(p["id"], p["version"]):
            (out / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, out / f)
    (out / "packs/index.json").write_text(
        json.dumps({**index, "packs": chosen}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / ".nojekyll").write_text("")  # GitHub Pages: serve files as they are

    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file() and ".git" not in f.relative_to(out).parts)
    print(f"wrote {out.relative_to(ROOT)}/  ({len(chosen)} packs, {size / 1e6:.1f} MB)")
    for p in chosen:
        print(f"  +  {p['id']}  v{p['version']}  {p.get('review')}")
    for pid, why in skipped:
        print(f"  -  {pid}  ({why})")


if __name__ == "__main__":
    main()
