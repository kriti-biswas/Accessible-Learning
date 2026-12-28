"""Offline test of tools/generate_pack.py with a fake model client (no API calls, no cost).

    .venv/bin/python tests/test_generate_pack.py

Checks: PDF + text extraction, request shape (structured output schema, models), local checks,
fact-check fan-out, pack writing + build_pack validation, review gating, report.
"""
import json

import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import generate_pack as gp  # noqa: E402

def text_of(content):
    """The text of a message's content (a string, or a list of blocks)."""
    return content if isinstance(content, str) else " ".join(b.get("text", "") for b in content if b.get("type") == "text")


SAMPLE = json.loads((ROOT / "packs/class7-science-nutrition-in-plants-hi/pack.json").read_text(encoding="utf-8"))


def draft_from_sample():
    secs = []
    for i, s in enumerate(SAMPLE["sections"]):  # only the first section keeps its example; the others come back empty
        ex = (i == 0 and s.get("example")) or {k: "" for k in gp.LEVEL_IDS}
        secs.append({"id": s["id"], "heading": s["heading"], "text": s["text"], "example": ex})
    quiz = [{"section_id": "s1", "question": q["question"], "options": q["options"],
             "answer": q["answer"], "explanation": q.get("explanation", "")} for q in SAMPLE["quiz"]]
    return {"title": {k: SAMPLE["title"] for k in gp.LEVEL_IDS}, "sections": secs,
            "glossary": SAMPLE["glossary"], "quiz": quiz}


def msg(obj):
    return types.SimpleNamespace(stop_reason="end_turn", stop_details=None,
                                 content=[types.SimpleNamespace(type="text", text=json.dumps(obj, ensure_ascii=False))])


class FakeStream:
    def __init__(self, m): self.m = m
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def get_final_message(self): return self.m


class FakeClient:
    def __init__(self):
        self.calls = []
        outer = self

        class Messages:
            def stream(self, **kw):
                outer.calls.append(("stream", kw))
                return FakeStream(msg(draft_from_sample()))

            def create(self, **kw):
                outer.calls.append(("create", kw))
                body = text_of(kw["messages"][0]["content"])
                verdict = "not_in_source" if "glossary" in body and '"term"' in body else "supported"
                return msg({"claims": [{"where": "simple", "text": "x", "verdict": verdict, "note": ""}]})

        self.messages = Messages()
        self.beta = types.SimpleNamespace(messages=self.messages)


def make_sources(tmp: Path):
    import pymupdf
    hi = "\n\n".join(s["text"]["original"] for s in SAMPLE["sections"])
    doc = pymupdf.open()
    for s in SAMPLE["sections"]:  # one section per page, so a long chapter still fits
        left = doc.new_page().insert_textbox(pymupdf.Rect(40, 40, 560, 800), s["text"]["english"], fontsize=9)
        assert left >= 0, f"section {s['id']} does not fit on a page"
    doc.save(tmp / "en.pdf")
    (tmp / "hi.txt").write_text(hi, encoding="utf-8")
    return tmp / "en.pdf", tmp / "hi.txt"


def main():
    failures = []

    def check(cond, what):
        print(("ok   " if cond else "FAIL ") + what)
        if not cond:
            failures.append(what)

    # --audience diploma adds the engineering rules and says "diploma, semester N" instead of "Class N"
    class _Cap:
        sent = {}

        class messages:  # noqa: N801
            @staticmethod
            def stream(**kw):
                _Cap.sent = kw

                class S:  # noqa: N801
                    def __enter__(self):
                        return self

                    def __exit__(self, *a):
                        return False

                    def get_final_message(self):
                        return type("M", (), {"stop_reason": "end_turn",
                                              "content": [type("B", (), {"type": "text", "text": "{}"})()]})()
                return S()
    gp.generate(_Cap(), "bedrock", "m", {"english": "Ohm's law"}, {"grade": 1, "subject": "Electrical", "audience": "diploma"})
    check("DIPLOMA ENGINEERING" in _Cap.sent["system"] and "semester 1" in text_of(_Cap.sent["messages"][0]["content"]),
          "diploma audience: engineering rules and semester in the request")
    gp.generate(_Cap(), "bedrock", "m", {"english": "Plants"}, {"grade": 7, "subject": "Science"})
    check("DIPLOMA" not in _Cap.sent["system"] and "Class 7" in text_of(_Cap.sent["messages"][0]["content"]), "school audience unchanged")

    # level labels say where the text comes from, both ways round
    lab = lambda copied: {lvl["id"]: (lvl["label"], lvl["source"]) for lvl in gp.levels_for(copied)}  # noqa: E731
    check(lab(["english"])["original"] == ("हिंदी — AI अनुवाद", "translation")
          and lab(["english"])["english"] == ("English — textbook", "textbook"), "English book only: Hindi marked as AI translation")
    check(lab(["original"])["english"] == ("English — AI translation", "translation")
          and lab(["original"])["original"] == ("हिंदी — पाठ्यपुस्तक", "textbook"), "Hindi book only: English marked as AI translation")
    check(lab(["english", "original"])["simple"][1] == "simplified", "easy Hindi always marked as AI simplified")

    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        gp.PACKS, gp.REVIEW = tmp / "packs", tmp / "review"
        gp.PACKS.mkdir()
        en, hi = make_sources(tmp)

        text = gp.extract(en)
        first_word = max(SAMPLE["sections"][0]["text"]["english"].split()[:12], key=len).strip(".,;:!?")
        check(first_word in text and text.startswith("[page 1]"), "PDF text extraction")
        check(gp.devanagari_share(hi.read_text(encoding="utf-8")) > 0.9, "Devanagari detection")
        check(gp.parse_pages("1-3,5", 6) == [0, 1, 2, 4], "page ranges")

        fake = FakeClient()
        args = ["--id", "test-pack", "--en", str(en), "--hi", str(hi), "--grade", "7", "--subject", "विज्ञान",
                "--source-title", "test source"]
        pack = gp.main(args, client=fake)

        kind, kw = fake.calls[0]
        check(kind == "stream" and kw["model"] == "claude-opus-5-5", "generation streams on Opus 5.5")
        check(kw["output_config"]["format"]["schema"] is gp.PACK_SCHEMA, "generation uses the pack JSON schema")
        check(kw.get("fallbacks") == "default" and "thinking" not in kw, "refusal fallback on, adaptive thinking default")
        user = text_of(kw["messages"][0]["content"])
        check('Level "english": COPY' in user and 'Level "original": COPY' in user, "source levels marked COPY")
        checks = [c for c in fake.calls if c[0] == "create"]
        check(len(checks) == len(SAMPLE["sections"]) + 1 and all(c[1]["model"] == "claude-haiku-5-5" for c in checks),
              "one Haiku fact check per section + glossary")
        check(checks[0][1]["system"][0].get("cache_control") == {"type": "ephemeral"}, "source text cached for fact checks")

        written = json.loads((gp.PACKS / "test-pack/pack.json").read_text(encoding="utf-8"))
        check(written["review"]["status"] == "pending" and written["version"] == 1, "pack written as pending v1")
        check(written["bytes"] > 0 and written["quiz"][0]["id"] == "q1", "pack validated by build_pack")
        check(sum("example" in s for s in written["sections"]) == 1, "empty examples dropped")
        check(written["source"]["copiedLevels"] == ["english", "original"], "copied levels recorded")

        report = json.loads((gp.REVIEW / "test-pack/report.json").read_text(encoding="utf-8"))
        sm = report["local"]["source_match"]
        check(all(v == 1.0 for v in sm["english"].values()) and all(v == 1.0 for v in sm["original"].values()),
              "source-match check: copied text matches")
        check(all(gp.source_match(x, text) == 0 for x in (
            "Plants eat rocks for breakfast every day.", "Leaves take in oxygen at night and release glucose into the soil.")),
            "source-match catches invented text, even against a whole chapter")
        last = gp.sentences(SAMPLE["sections"][-1]["text"]["english"])[-1]
        check(gp.source_match(last, text) == 1.0, "source-match finds a copied sentence anywhere in the chapter")
        split = "Since it deprives the host of\nvaluable nutrients,\nYou often see slimy, green patches.\nIt is called the parasite."
        check(gp.source_match("Since it deprives the host of valuable nutrients, it is called the parasite.", split) == 1.0,
              "source-match: a sentence split by the page layout still counts")
        check(gp.norm("किताब, पौधे।") == "किताब पौधे", "Hindi vowel signs kept when comparing")
        hi_src = hi.read_text(encoding="utf-8")
        check(gp.source_match(SAMPLE["sections"][0]["text"]["original"], hi_src) == 1.0
              and gp.source_match(SAMPLE["sections"][0]["text"]["simple"], hi_src) < 0.5,
              "Hindi: textbook text matches, rewritten easy Hindi does not")
        check(0 < report["unsupported_rate"] < 0.5, "fact-check rate computed")
        md = (gp.REVIEW / "test-pack/report.md").read_text(encoding="utf-8")
        check("Flagged by fact check" in md and "pending teacher review" in md, "markdown report")

        try:
            gp.main(args, client=FakeClient())
            check(False, "refuses to overwrite without --force")
        except SystemExit as e:
            check("--force" in str(e), "refuses to overwrite without --force")
        gp.main(args + ["--force"], client=FakeClient())
        v2 = json.loads((gp.PACKS / "test-pack/pack.json").read_text(encoding="utf-8"))["version"]
        check(v2 == 2, "--force bumps version")

        before = (gp.PACKS / "test-pack/pack.json").read_text(encoding="utf-8")
        rc = FakeClient()
        gp.main(["--id", "test-pack", "--en", str(en), "--hi", str(hi), "--recheck"], client=rc)
        check(all(c[0] == "create" for c in rc.calls) and len(rc.calls) == len(SAMPLE["sections"]) + 1,
              "--recheck runs only the fact check, no generation")
        check((gp.PACKS / "test-pack/pack.json").read_text(encoding="utf-8") == before, "--recheck leaves pack.json alone")
        check(json.loads(before)["quiz"][0]["section"] == "s1", "quiz keeps its section link")

        garbled = "पाादपोंं मेंं जैैव प्रक्रम। सूर््य ततथा वृृद्धििĦ पििYछलेे जलयुुक्\u200d\u200dत\u200dत"
        check(gp.hindi_garble_score(garbled) > 0.005 and gp.hindi_garble_score(hi.read_text(encoding="utf-8")) == 0,
              "detects garbled Hindi PDF text, not clean text")
        check(gp.clean_hindi(garbled) == "पादपों में जैव प्रक्रम। सूर्य तथा वृद्धि पिछले जलयुक्त", "cleans garbled Hindi")
        for w in ("कक्षा", "उत्तर", "अड्डा", "पत्तियों", "हरी पत्ती में CO2 जाती है"):
            assert gp.clean_hindi(w) == w, w
        check(True, "leaves correct Hindi words alone")

        broken = FakeClient()
        def boom(**kw): raise RuntimeError("403 token expired")
        broken.messages.create = boom
        try:
            gp.main(["--id", "test-pack-2", "--en", str(en), "--grade", "7", "--subject", "x"], client=broken)
            check(False, "fact-check failure keeps the generated pack")
        except SystemExit as e:
            check("--recheck" in str(e) and (gp.PACKS / "test-pack-2/pack.json").exists()
                  and (gp.REVIEW / "test-pack-2/draft.json").exists(), "fact-check failure keeps the generated pack")

        check(gp.chrf("the cat sat", "the cat sat") == 100.0 and gp.chrf("abc", "xyz") == 0.0, "chrF bounds")
        check(40 < gp.chrf("the cat sat on the mat", "the cat is on the mat") < 100, "chrF partial")

        bad = types.SimpleNamespace(stop_reason="refusal", stop_details=None, content=[])
        try:
            gp.message_json(bad, "x")
            check(False, "refusal raises")
        except RuntimeError:
            check(True, "refusal raises")

        # formulas: MathML is checked against an allowlist; every placeholder must be defined and readable aloud
        from build_pack import mathml_problem
        ohm = '<math><mi>V</mi><mo>=</mo><mi>I</mi><mo>&#x2062;</mo><mi>R</mi></math>'
        check(mathml_problem(ohm) is None, "plain MathML accepted")
        check("not allowed" in (mathml_problem('<math><mi>x</mi><script>alert(1)</script></math>') or ""), "script in MathML rejected")
        check("not allowed" in (mathml_problem('<math><mi onclick="x()">x</mi></math>') or ""), "event attribute rejected")
        check("not allowed" in (mathml_problem('<math><mi href="javascript:x">x</mi></math>') or ""), "href rejected")
        check("one <math>" in (mathml_problem('<mrow><mi>x</mi></mrow>') or ""), "root must be <math>")
        check("well-formed" in (mathml_problem('<math><mi>x</math>') or ""), "broken markup rejected")
        sp = {k: "V equals I R" for k in gp.LEVEL_IDS}
        fd = draft_from_sample()
        fd["sections"][0]["text"] = {k: v + " {{f:ohm}}" for k, v in fd["sections"][0]["text"].items()}
        fd["formulas"] = [{"id": "ohm", "mathml": ohm, "speech": sp}]
        check(gp.formula_problems(fd) == [], "defined + used formula passes")
        fd["formulas"].append({"id": "spare", "mathml": "<math><mi>x</mi></math>", "speech": {"english": "x"}})
        fd["quiz"][0]["question"] += " {{f:nope}}"
        probs = " | ".join(gp.formula_problems(fd))
        check("nope}} is used but not defined" in probs and "spare is defined but never used" in probs
              and "spare: no read-aloud" in probs, "formula problems reported")
        sd = {"sections": [{"text": {"english": "a {{f1}} b {{x}}"}}], "formulas": [{"id": "f1", "mathml": ohm, "speech": sp}]}
        check(gp.fix_formula_refs(sd) == 1 and sd["sections"][0]["text"]["english"] == "a {{f:f1}} b {{x}}"
              and any("{{x}} is not a formula" in x for x in gp.formula_problems(sd)), "{{f1}} slip fixed; stray {{x}} reported")
        check(gp.math_garble_score("V\n=\nI\nR\nOhm's law relates voltage") > 0.5
              and gp.math_garble_score("A normal line of text.\nAnother line.") == 0, "garbled-formula score")
        imgs = gp.page_images(en, "1")
        check(len(imgs) == 2 and imgs[1]["type"] == "image" and imgs[1]["source"]["media_type"] == "image/jpeg",
              "page images are JPEG blocks")

    print(f"\n{'all passed' if not failures else f'{len(failures)} FAILED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
