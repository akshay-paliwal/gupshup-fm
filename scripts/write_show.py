"""Typed notes -> facts -> show script. Text only unless you pass --audio.

    python scripts/write_show.py                       # uses data/pilot_day.json
    python scripts/write_show.py data/other_day.json --audio

Text costs well under ₹1 per run. --audio voices the script (about ₹3) into out/.
Repeated runs on the same input are served from cache/ for free.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from radio_ghar.audio import DELIVERIES, QUOTE_VOICES, join_wavs, speak, voice_for
from radio_ghar.facts import extract_facts
from radio_ghar.show import write_show


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("day", nargs="?", default=str(ROOT / "data" / "pilot_day.json"))
    parser.add_argument("--audio", action="store_true", help="also voice the script")
    args = parser.parse_args()
    day = json.loads(Path(args.day).read_text())

    today = []
    for note in day["notes"]:
        for fact in extract_facts(note["member"], note["text"], day["date"]):
            if fact["sensitive"]:
                continue  # held back until the member approves (not built yet)
            today.append({"id": f"F{len(today) + 1}", "member": note["member"],
                          "text": fact["text"], "quote": fact["quote"], "mood": fact["mood"],
                          "topic": fact["topic"]})

    quiet = [{"id": f"Q{i}", **q} for i, q in enumerate(day["quiet"], 1)]
    lines, report = write_show(today, day["history"], quiet, day["date"], day["names"],
                                 set(day["members"]))

    names = day["names"]
    def who(line):
        if line.get("kind") == "quote":
            return f"{line['speaker']} (own words)"
        return {"host": "Host", "mummy": "Mummy (reminder)"}.get(line["speaker"].lower(), line["speaker"])

    print(f"RADIO GHAR 98.3 · {day['date']}\n")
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
        member_voices = {m.lower(): QUOTE_VOICES[g] for m, g in day["members"].items()}
        clips = [(speak(l["text"], voice_for(l["speaker"], member_voices), l["delivery"]),
                  DELIVERIES[l["delivery"]].pause_before) for l in lines]
        out = ROOT / "out" / f"show_{day['date']}.wav"
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(join_wavs(clips))
        print(f"\nAUDIO: {out}")


if __name__ == "__main__":
    main()
