#!/usr/bin/env python3
"""Record that a teacher has reviewed a generated pack, so make_qr.py will publish it.

    python3 tools/approve_pack.py <pack-id> --reviewer "Science teacher, GMS Rampur"
    python3 tools/approve_pack.py <pack-id> --reopen      # back to pending after big edits

Run it only after the teacher has read the chapter in the app at every reading level,
gone through review/<pack-id>/report.md, and fixed anything wrong in pack.json.
Use a role or initials for --reviewer if the teacher prefers not to be named;
the pack is public.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

PACKS = Path(__file__).resolve().parent.parent / "packs"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--reviewer", help="who reviewed it (role or initials is fine)")
    g.add_argument("--reopen", action="store_true", help="mark as pending review again")
    args = ap.parse_args()

    f = PACKS / args.pack / "pack.json"
    if not f.is_file():
        sys.exit(f"no such pack: {args.pack}")
    p = json.loads(f.read_text(encoding="utf-8"))
    if args.reopen:
        p["review"] = {"status": "pending"}
    else:
        if p.get("private"):
            sys.exit(f"{args.pack} is marked private (a test made from material that may not be shared); not approving it")
        if not args.reviewer.strip():
            sys.exit("--reviewer must not be empty")
        p["review"] = {"status": "approved", "by": args.reviewer.strip(),
                       "date": dt.date.today().isoformat()}
        p["version"] = int(p.get("version", 0)) + 1  # phones pick up the reviewed text
    f.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.pack}: review {p['review']['status']}, version {p['version']}. Now run: python3 tools/build_pack.py")


if __name__ == "__main__":
    main()
