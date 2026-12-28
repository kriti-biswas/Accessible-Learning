"""Tests for tools/add_figures.py (no network: a made-up PDF and a fake model client).

Run: .venv/bin/python tests/test_add_figures.py
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import add_figures as A  # noqa: E402

ok = 0


def check(cond, msg):
    global ok
    assert cond, msg
    ok += 1
    print("ok", msg)


def png(w, h, rgb):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, w, h), False)
    pix.set_rect(pix.irect, rgb)
    return pix.tobytes("png")


def make_pdf(path):
    doc = pymupdf.open()
    stamp = png(300, 300, (230, 230, 230))
    for n in range(4):
        page = doc.new_page(width=595, height=842)
        page.insert_image(pymupdf.Rect(100, 200, 500, 600), stream=stamp)  # watermark on every page
        page.insert_text((72, 80), f"Page {n + 1} body text.", fontsize=11)
        if n == 1:
            page.insert_image(pymupdf.Rect(72, 300, 272, 450), stream=png(200, 150, (20, 160, 40)))
            page.insert_text((280, 330), "leaf", fontsize=10)  # a label beside the picture
            page.insert_text((72, 470), "Fig. 1.2 A green leaf", fontsize=10)  # caption: not in the crop
        if n == 2:
            page.insert_image(pymupdf.Rect(72, 100, 472, 120), stream=png(400, 20, (0, 0, 200)))  # heading banner
    doc.save(path)


tmp = Path(tempfile.mkdtemp())
try:
    pdf = tmp / "ch.pdf"
    make_pdf(pdf)
    figs = A.find_figures(pdf)
    check(len(figs) == 1, f"one figure found (watermark and banner ignored): {len(figs)}")
    f = figs[0]
    check(f["page"] == 2 and f["caption"].startswith("Fig. 1.2"), "figure page and caption recorded")
    check(f["jpeg"][:2] == b"\xff\xd8" and f["w"] <= A.MAX_PX, "cropped to a small JPEG")

    # a circuit drawn only with straight horizontal and vertical lines (zero-height / zero-width boxes in PyMuPDF),
    # on pages with no pictures: found as one vector diagram
    cdoc = pymupdf.open()
    cdoc.new_page(width=595, height=842).insert_text((72, 80), "Text only.", fontsize=11)
    cp = cdoc.new_page(width=595, height=842)
    cp.insert_text((72, 80), "A simple circuit.", fontsize=11)
    x0, y0, x1, y1 = 150, 300, 400, 450
    for p, q in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, 360)), ((x0, 390), (x0, y0)),
                 ((135, 360), (165, 360)), ((142, 370), (158, 370)), ((135, 380), (165, 380)), ((142, 390), (158, 390))]:
        cp.draw_line(p, q)  # four wires and a battery, each line on its own
    cp.insert_text((300, 470), "I = 2 A", fontsize=10)
    cdoc.save(tmp / "circuit.pdf")
    cf = A.find_figures(tmp / "circuit.pdf")
    check(len(cf) == 1 and cf[0]["page"] == 2 and cf[0]["w"] > 200,
          f"circuit drawn with straight lines found as a figure: {[(x['page'], x['w']) for x in cf]}")

    q = {"id": "q1", "question": "What colour is the leaf?", "options": ["red", "green", "blue"], "answer": 1}
    good = {"question": "q1", "figure": "F1", "alt": "The picture shows a leaf on a plain background.", "why": ""}
    check(A.check_match(good, q, {"F1"}) == [], "good match passes")
    check(A.check_match(dict(good, alt="The picture shows a green leaf."), q, {"F1"}), "alt naming the answer rejected")
    check(A.check_match(dict(good, alt="The picture shows a leaf: big."), q, {"F1"}), "colon in alt rejected")
    check(A.check_match(dict(good, figure="F9"), q, {"F1"}), "unknown figure rejected")
    one = "चित्र के पहले भाग में एक डिब्बा है।"
    three = one + " दूसरे भाग में एक गोल स्रोत है। तीसरे भाग में तीर वाला स्रोत है।"
    check(A.check_match(dict(good, alt=one), q, {"F1"}, ["a", "b", "c"]), "multi-part figure: one part only rejected")
    check(A.check_match(dict(good, alt=three), q, {"F1"}, ["a", "b", "c"]) == [], "multi-part figure: every part described passes")
    check(A.PART_LABEL.match("(b) Ideal voltage source") and A.PART_LABEL.match("(ख)") and not A.PART_LABEL.match("(V) volt"),
          "part labels recognised")
    q2 = {"id": "q2", "question": "Pot A is in the sun. Which pot grows best?", "options": ["pot b", "pot a"], "answer": 1}
    check(A.check_match(dict(good, question="q2", alt="The picture shows pot A in the sun."), q2, {"F1"}) == [],
          "answer already in the question is not a give-away")

    # end to end with a fake client, in a scratch packs/ and review/ folder
    packs, review = tmp / "packs", tmp / "review"
    (packs / "demo").mkdir(parents=True)
    pack = {"schema": 1, "id": "demo", "version": 2, "title": "Demo", "lang": "en-IN",
            "levels": [{"id": "english", "label": "English", "lang": "en-IN"}],
            "sections": [{"id": "s1", "heading": "H", "text": "T"}],
            "quiz": [dict(q), {"id": "q2", "question": "Q?", "options": ["a", "b"], "answer": 0}],
            "review": {"status": "approved"}}
    (packs / "demo" / "pack.json").write_text(json.dumps(pack), encoding="utf-8")
    A.PACKS, A.REVIEW = packs, review

    class Msg:
        stop_reason = "end_turn"

        def __init__(self, text):
            self.content = [type("B", (), {"type": "text", "text": text})()]

    class Fake:
        sent = None

        class messages:  # noqa: N801
            @staticmethod
            def stream(**kw):
                Fake.sent = kw
                out = {"matches": [good, {"question": "q2", "figure": "", "alt": "", "why": "none fits"}]}
                class S:  # noqa: N801
                    def __enter__(self):
                        return self

                    def __exit__(self, *a):
                        return False

                    def get_final_message(self):
                        return Msg(json.dumps(out))
                return S()

    A.main(["demo", "--pdf", str(pdf)], client=Fake())
    imgs = [c for c in Fake.sent["messages"][0]["content"] if c["type"] == "image"]
    check(len(imgs) == 1, "the crop was sent to the model as an image")
    out = json.loads((packs / "demo" / "pack.json").read_text(encoding="utf-8"))
    check(out["quiz"][0]["image"] == "img/q1.jpg" and out["quiz"][0]["imageAlt"] == good["alt"], "figure attached")
    check("image" not in out["quiz"][1], "no figure where none fits")
    check(out["version"] == 3 and out["review"]["status"] == "pending", "approved pack: version bumped, back to pending review")
    check(out["files"] == ["img/q1.jpg"], "figure listed in files, so it is downloaded for offline use")
    check((review / "demo" / "figures.html").is_file() and (review / "demo" / "figures.json").is_file(),
          "review sheet and saved matches written")
    A.main(["demo", "--remove"])
    out = json.loads((packs / "demo" / "pack.json").read_text(encoding="utf-8"))
    check("image" not in out["quiz"][0] and out["files"] == [], "--remove takes figures out again")
finally:
    shutil.rmtree(tmp)

print(f"ALL PASSED ({ok} checks)")
