#!/usr/bin/env python3
"""Record Hindi audio for a pack's sections with AI4Bharat Indic Parler-TTS (open source).

    .venv/bin/python tools/make_audio.py <pack-id>                     # easy-Hindi level only
    .venv/bin/python tools/make_audio.py <pack-id> --levels simple original

Writes packs/<id>/audio/<section>-<level>.opus (mono, 24 kbit/s, about 3 KB per second) and
adds them to each section's "audio" map; then run tools/build_pack.py. Without audio files the
app uses the phone's own offline voice, so this step is optional.

Needs: pip install -r requirements-genai.txt, and ffmpeg (to encode Opus). Runs on CPU, but a
GPU is much faster. Re-running skips files that already exist (use --force to redo them).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKS = Path(__file__).resolve().parent.parent / "packs"
MODEL = "ai4bharat/indic-parler-tts"
VOICE = ("Divya speaks in a clear, slow and friendly voice, like a teacher reading to a child. "
         "The recording is very high quality with no background noise.")


def chunks(text, limit=200):
    """Parler-TTS works best on short inputs: split on sentence ends, then pack up to `limit` chars."""
    out, cur = [], ""
    for s in re.split(r"(?<=[।.?!])\s+|\n+", text):
        s = s.strip()
        if not s:
            continue
        if cur and len(cur) + len(s) + 1 > limit:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    return out + ([cur] if cur else [])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack")
    ap.add_argument("--levels", nargs="+", default=["simple"])
    ap.add_argument("--voice", default=VOICE, help="Parler-TTS voice description")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found (needed to encode .opus)")
    try:
        import numpy as np
        import soundfile as sf
        import torch
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer
    except ImportError:
        sys.exit("missing dependencies: .venv/bin/pip install -r requirements-genai.txt")

    pack_dir = PACKS / args.pack
    f = pack_dir / "pack.json"
    if not f.is_file():
        sys.exit(f"no such pack: {args.pack}")
    p = json.loads(f.read_text(encoding="utf-8"))
    level_ids = [lvl["id"] for lvl in p["levels"]]
    for lvl in args.levels:
        if lvl not in level_ids:
            sys.exit(f"unknown level {lvl!r}; pack has {level_ids}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = ParlerTTSForConditionalGeneration.from_pretrained(MODEL).to(device)
    tok = AutoTokenizer.from_pretrained(MODEL)
    desc_tok = AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path)
    desc = desc_tok(args.voice, return_tensors="pt").to(device)
    rate = model.config.sampling_rate
    gap = np.zeros(int(0.35 * rate), dtype=np.float32)

    (pack_dir / "audio").mkdir(exist_ok=True)
    made = 0
    for s in p["sections"]:
        for lvl in args.levels:
            text = s["text"] if isinstance(s["text"], str) else s["text"].get(lvl, "")
            head = s["heading"] if isinstance(s["heading"], str) else s["heading"].get(lvl, "")
            if not text.strip():
                continue
            rel = f"audio/{s['id']}-{lvl}.opus"
            if (pack_dir / rel).exists() and not args.force:
                s.setdefault("audio", {})[lvl] = rel
                continue
            parts = []
            for c in chunks(f"{head}। {text}"):
                prompt = tok(c, return_tensors="pt").to(device)
                with torch.no_grad():
                    gen = model.generate(input_ids=desc.input_ids, attention_mask=desc.attention_mask,
                                         prompt_input_ids=prompt.input_ids,
                                         prompt_attention_mask=prompt.attention_mask)
                parts += [gen.cpu().numpy().squeeze().astype(np.float32), gap]
            with tempfile.NamedTemporaryFile(suffix=".wav") as wav:
                sf.write(wav.name, np.concatenate(parts), rate)
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav.name, "-ac", "1",
                                "-c:a", "libopus", "-b:a", "24k", "-application", "voip",
                                str(pack_dir / rel)], check=True)
            s.setdefault("audio", {})[lvl] = rel
            made += 1
            print(f"{rel}  {(pack_dir / rel).stat().st_size / 1024:.0f} KB")

    p["version"] = int(p.get("version", 0)) + 1
    f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{made} new audio files; version {p['version']}. Now run: python3 tools/build_pack.py {args.pack}")


if __name__ == "__main__":
    main()
