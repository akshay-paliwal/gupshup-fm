"""Typed notes -> facts -> show script. Text only unless you pass --audio.

    python scripts/write_show.py                       # uses data/pilot_day.json
    python scripts/write_show.py data/other_day.json --audio

A new episode costs about 8 credits in text (see cache/usage.jsonl); --audio adds the
voices. Repeated runs on the same input are served from cache/ for free.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gupshup.pipeline import facts_for_notes, make_script, render_audio


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("day", nargs="?", default=str(ROOT / "data" / "pilot_day.json"))
    parser.add_argument("--audio", action="store_true", help="also voice the script")
    args = parser.parse_args()
    day = json.loads(Path(args.day).read_text())

    today = facts_for_notes(day["notes"], day["date"])
    lines, report = make_script(today, day["history"], day["quiet"], day["date"], day["names"],
                                set(day["members"]))
    quiet = day["quiet"]

    names = day["names"]
    def who(line):
        if line.get("kind") == "quote":
            return f"{line['speaker']} (own words)"
        return {"host": "Host", "mummy": "Mummy (reminder)"}.get(line["speaker"].lower(), line["speaker"])

    print(f"GUPSHUP FM · {day['date']}\n")
    print("VOICE NOTES")
    for note in day["notes"]:
        print(f"  {note['member']}: {note['text']}")
    if quiet:
        print("QUIET: " + ", ".join(f"{q['member']} ({q['days']} days, {q['level']})" for q in quiet))

    print("\nEPISODE SCRIPT")
    for line in lines:
        print(f"  {who(line):18s} {line['text']}")

    print("\n" + "-" * 70 + "\nDETAILS\n")
    print("FACTS")
    for f in today + day["history"]:
        print(f"  {f['id']:4s} {f['member']:8s} {f['text']}")
    print("\nSCRIPT WITH SOURCES")
    for line in lines:
        ids = ",".join(line["fact_ids"])
        print(f"  [{line['speaker']}/{line['delivery']}] {line['text']}   ({ids})")
    print("\nSEGMENTS")
    for member, notes in report["angles"].items():
        print(f"  {member}: {notes['angle']}")
        print(f"    clean versions: {notes['clean']}")
        for problem in notes["rejected"]:
            print(f"    rejected: {problem}")
        if "scores" in notes:
            scores = "  ".join(f"#{s['candidate']} sense {s['sense']} faithful {s['faithful']} funny {s['funny']}"
                               for s in notes["scores"])
            print(f"    judge: {scores}")
            print(f"    why: {notes['reason']}")
    print("SWAPPED TO NEXT-BEST VERSION: " + (", ".join(report["swapped"]) or "none"))
    print("FLAGGED BY FACT CHECK:" + ("" if report["removed"] else " none"))
    for r in report["removed"]:
        print(f"  {r['text']}  <- {r['reason']}")
    print("PROBLEMS: " + ("none" if not report["problems"] else ""))
    for p in report["problems"]:
        print("  " + p)

    if args.audio:
        out = ROOT / "out" / f"show_{day['date']}.wav"
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(render_audio(lines, day["members"]))
        print(f"\nAUDIO: {out}")


if __name__ == "__main__":
    main()
