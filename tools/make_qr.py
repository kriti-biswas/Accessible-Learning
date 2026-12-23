#!/usr/bin/env python3
"""Generate one QR code per chapter pack, plus a printable sheet.

    python3 tools/make_qr.py --base-url https://<your-site>/            # all packs
    python3 tools/make_qr.py --base-url https://<your-site>/ <pack-id>  # just one
    python3 tools/make_qr.py --base-url https://<your-site>/ --one      # ONE code for all the chapters

--one encodes <base-url>?packs=<id>,<id>,…: one scan downloads every chapter listed (qr/all-chapters.svg).
Packs marked "private": true are left out unless --include-private (codes for your own testing only).

Each QR encodes  <base-url>?pack=<id>. Scanning it opens the app, which downloads that
chapter for offline use. Output: qr/<id>.svg and qr/sheet.html (print it, or paste the
SVGs into worksheets and textbook pages). --one writes qr/all-chapters.svg and qr/sheet-all-chapters.html.
--out picks another folder, e.g. --out qr-public for the codes of the public site.

Existing files are never overwritten (printed codes must keep matching their files): if a name is taken
by a different code, the new one gets the next free number (all-chapters-2.svg + sheet-all-chapters-2.html).
If the same code is already there, nothing is written.

Needs:  pip install -r requirements.txt   (the "qrcode" package; SVG output, no Pillow)
"""
import argparse
import html
import re
import json
import sys
from pathlib import Path
from urllib.parse import urlencode, urlsplit

try:
    import qrcode
    import qrcode.image.svg
except ImportError:
    sys.exit("missing dependency: run  pip install -r requirements.txt")

ROOT = Path(__file__).resolve().parent.parent
PACKS = ROOT / "packs"


def pack_url(base: str, pack_id: str) -> str:
    return f"{base}?{urlencode({'pack': pack_id})}"


def packs_url(base: str, ids) -> str:
    return f"{base}?packs={','.join(ids)}"  # ids are a-z 0-9 - only: nothing to escape


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True, help="where the app is hosted, e.g. https://example.github.io/saral/")
    ap.add_argument("--allow-draft", action="store_true",
                    help="also make QR codes for packs still pending teacher review (for testing only)")
    ap.add_argument("--include-private", action="store_true",
                    help='also packs marked "private": true (codes for your own testing; never print or share them)')
    ap.add_argument("--one", action="store_true", help="one QR code that downloads all the chosen chapters")
    ap.add_argument("--out", default="qr", help="output folder inside the project (default: qr/)")
    ap.add_argument("packs", nargs="*", help="pack ids (default: all in packs/index.json)")
    args = ap.parse_args()

    base = args.base_url if args.base_url.endswith("/") else args.base_url + "/"
    parts = urlsplit(base)
    if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
        print("warning: phones only install the app and work offline over https://", file=sys.stderr)
    if parts.query or parts.fragment:
        sys.exit("--base-url must not contain ? or #")

    index_file = PACKS / "index.json"
    if not index_file.is_file():
        sys.exit("packs/index.json missing: run  python3 tools/build_pack.py  first")
    packs = json.loads(index_file.read_text(encoding="utf-8"))["packs"]
    if args.packs:
        known = {p["id"] for p in packs}
        missing = set(args.packs) - known
        if missing:
            sys.exit(f"not in packs/index.json: {', '.join(sorted(missing))}")
        packs = [p for p in packs if p["id"] in args.packs]

    private = [p["id"] for p in packs if p.get("private")]
    if private and args.include_private:
        print(f"including private packs (for your own testing only, do not share these codes): {', '.join(private)}",
              file=sys.stderr)
    elif private:
        print(f"left out (private; --include-private for your own testing): {', '.join(private)}", file=sys.stderr)
        packs = [p for p in packs if not p.get("private")]
    drafts = [p["id"] for p in packs if p.get("review") not in (None, "approved")]
    if drafts and not args.allow_draft:
        print(f"skipping packs not yet approved by a teacher: {', '.join(drafts)} "
              "(run tools/approve_pack.py, or pass --allow-draft for testing)", file=sys.stderr)
        packs = [p for p in packs if p["id"] not in drafts]
    if not packs:
        sys.exit("no approved packs to make QR codes for")

    out = (ROOT / args.out).resolve()
    if out == ROOT or ROOT not in out.parents:
        sys.exit(f"--out must be a folder inside the project: {out}")
    out.mkdir(exist_ok=True)
    rel = out.relative_to(ROOT)
    cards, svgs = [], []  # svgs: (file stem, svg bytes, url)

    def svg(url):
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4,
                           image_factory=qrcode.image.svg.SvgPathImage)
        qr.add_data(url)
        qr.make(fit=True)
        return qr.make_image().to_string(), qr.version

    if args.one:
        url = packs_url(base, [p["id"] for p in packs])
        data, version = svg(url)
        svgs.append(("all-chapters", data, url))
        print(f"all chapters  ->  {url}  ({len(packs)} chapters, QR version {version})")
        if version > 10:
            print("warning: that is a dense code; cheap phone cameras may struggle. Print it large (8 cm+).", file=sys.stderr)
        size_kb = round(sum(p.get("bytes") or 0 for p in packs) / 1024)
        titles = "<br>".join(html.escape(p["title"]) for p in packs)
        cards.append(f"""
  <figure class="card">
    <img src="{{all-chapters}}" alt="QR code for all {len(packs)} chapters">
    <figcaption lang="hi">
      <strong>सभी अध्याय · All chapters ({len(packs)})</strong><br>{titles}<br>
      एक बार स्कैन करें — सब अध्याय बिना इंटरनेट के · Scan once to study all chapters offline<br>
      <small>{size_kb} KB · {html.escape(url)}</small>
    </figcaption>
  </figure>""")
    for p in ([] if args.one else packs):
        url = pack_url(base, p["id"])
        svgs.append((p["id"], svg(url)[0], url))
        print(f"{p['id']}  ->  {url}")
        size_kb = round((p.get("bytes") or 0) / 1024)
        cards.append(f"""
  <figure class="card">
    <img src="{{{p['id']}}}" alt="QR code for {html.escape(p['title'])}">
    <figcaption lang="{html.escape(p.get('lang') or 'hi')}">
      <strong>{html.escape(p['title'])}</strong><br>
      स्कैन करें — बिना इंटरनेट के पढ़ें, सुनें और टेस्ट दें · Scan to study offline<br>
      <small>{size_kb} KB · {html.escape(url)}</small>
    </figcaption>
  </figure>""")

    sheet = f"""<!doctype html>
<html lang="hi"><head><meta charset="utf-8"><title>QR codes — Saral Seekh</title>
<style>
  body {{ font-family: system-ui, "Noto Sans Devanagari", sans-serif; margin: 1cm; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(7cm, 1fr)); gap: 1cm; }}
  .card {{ margin: 0; padding: .5cm; border: 1px dashed #999; text-align: center; break-inside: avoid; }}
  .card img {{ width: 5cm; height: 5cm; }}
  small {{ color: #555; word-break: break-all; }}
</style></head>
<body><div class="grid">{''.join(cards)}
</div></body></html>
"""
    # Never overwrite: an SVG already holding the same code is reused; otherwise the first free number is taken
    # (the same number for every file of this run, so the sheet and its codes stay together).
    sheet_stem = "sheet-all-chapters" if args.one else "sheet"
    def same_code(f, data):  # compare the code's modules, not the bytes (older files have an XML header)
        d = lambda b: re.search(rb' d="([^"]*)"', b)
        a, b = d(f.read_bytes()), d(data)
        return bool(a and b and a.group(1) == b.group(1))

    def name(stem, n):
        return f"{stem}{'' if n == 1 else f'-{n}'}"
    n = 1
    while True:
        clash = False
        for stem, data, _ in svgs:
            f = out / f"{name(stem, n)}.svg"
            if f.exists() and not same_code(f, data):
                clash = True
        if not clash:
            break
        n += 1
    for stem, data, _ in svgs:
        f = out / f"{name(stem, n)}.svg"
        if f.exists():
            print(f"{rel}/{f.name}  unchanged (same code)")
        else:
            f.write_bytes(data)
            print(f"{rel}/{f.name}  written")
        sheet = sheet.replace("{" + stem + "}", html.escape(f.name))
    sf = out / f"{name(sheet_stem, n)}.html"
    if sf.exists() and sf.read_text(encoding="utf-8") == sheet:
        print(f"{rel}/{sf.name}  unchanged")
    else:
        while sf.exists():  # a different sheet under this name (e.g. edited by hand): never replace it
            n += 1
            sf = out / f"{name(sheet_stem, n)}.html"
        sf.write_text(sheet, encoding="utf-8")
        print(f"{rel}/{sf.name}  written (open and print)")


if __name__ == "__main__":
    main()
