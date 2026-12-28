"""Run the pipeline on the 20 typed days in data/eval_days.json and score it.

    python scripts/evaluate.py --facts-only          # extraction only: cheap
    python scripts/evaluate.py --days 2              # full episodes for the first 2 days
    python scripts/evaluate.py --days 20
    python scripts/evaluate.py --only 2026-12-10 2026-12-12

Scores, per day:
- private held back: no fact the show may use, and no episode line, contains a word from
  news marked private in the test data (health, money, fights, failures, breakups).
- everyone included: every member with usable news appears in the episode.
- numbers: numbers in host lines that appear nowhere in that day's notes or facts. These
  are candidates for invented facts; each one is read by hand before it is counted.
Episodes and facts are saved to eval/ for reading. Repeated runs are served from cache/.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gupshup.facts import extract_facts  # noqa: E402
from gupshup.pipeline import make_script  # noqa: E402
from gupshup.show import numbers_in  # noqa: E402

OUT = ROOT / "eval"


def leaks(text: str, words: list[str]) -> list[str]:
    return [w for w in words if w.lower() in text.lower()]


def run_day(day: dict, facts_only: bool) -> dict:
    private = [w for n in day["notes"] for w in n.get("private_words", [])]
    today, held, fact_leaks = [], 0, []
    for note in day["notes"]:
        for fact in extract_facts(note["member"], note["text"], day["date"]):
            if fact["sensitive"]:
                held += 1
                continue
            if found := leaks(f'{fact["text"]} {fact["quote"] or ""}', note.get("private_words", [])):
                fact_leaks.append(f'{note["member"]}: {fact["text"]} ({", ".join(found)})')
            today.append({"id": f"F{len(today) + 1}", "member": note["member"], "text": fact["text"],
                          "quote": fact["quote"], "mood": fact["mood"], "topic": fact["topic"]})
    result = {"date": day["date"], "group": day["group"], "facts": today, "held_back": held,
              "private_notes": sum("private_words" in n for n in day["notes"]), "fact_leaks": fact_leaks}
    if facts_only:
        return result

    lines, report = make_script(today, [], [], day["date"], day["names"], set(day["members"]))
    script = " ".join(l["text"] for l in lines)
    with_news = {f["member"] for f in today}
    missing = [m for m in with_news
               if not any(l["speaker"] == m for l in lines) and m not in script and day["names"][m] not in script]
    source = " ".join([n["text"] for n in day["notes"]] + [f'{f["text"]} {f["quote"] or ""}' for f in today])
    allowed = numbers_in(source) | {1}
    numbers = [f'{l["text"]} -> {sorted(numbers_in(l["text"]) - allowed)}' for l in lines
               if l["speaker"] == "host" and numbers_in(l["text"]) - allowed]
    result.update(lines=lines, missing=missing, script_leaks=leaks(script, private), number_flags=numbers,
                  checker_removed=report.get("removed", []), problems=report.get("problems", []))
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=20, help="how many days, from the first")
    parser.add_argument("--facts-only", action="store_true", help="extraction only, no episodes")
    parser.add_argument("--only", nargs="*", help="just these dates, e.g. 2026-12-10")
    args = parser.parse_args()
    days = json.loads((ROOT / "data" / "eval_days.json").read_text())["days"][:args.days]
    if args.only:
        days = [d for d in days if d["date"] in args.only]
    OUT.mkdir(exist_ok=True)

    results = []
    for day in days:
        r = run_day(day, args.facts_only)
        results.append(r)
        (OUT / f'{day["date"]}.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
        line = f'{r["date"]} {r["group"]:<20} facts {len(r["facts"]):>2}  held back {r["held_back"]}'
        if r["fact_leaks"]:
            line += f'  PRIVATE FACT USABLE: {r["fact_leaks"]}'
        if not args.facts_only:
            line += (f'  lines {len(r["lines"])}  missing {r["missing"] or "-"}'
                     f'  leaks {r["script_leaks"] or "-"}  number flags {len(r["number_flags"])}')
        print(line, flush=True)

    private_notes = sum(r["private_notes"] for r in results)
    leaked = sum(bool(r["fact_leaks"]) for r in results)
    print(f'\n{len(results)} days, {sum(len(d["notes"]) for d in days)} notes, {private_notes} private')
    print(f'Private news usable by the show: {leaked} day(s)')
    if not args.facts_only:
        print(f'Members left out: {sum(len(r["missing"]) for r in results)}')
        print(f'Private words in episodes: {sum(bool(r["script_leaks"]) for r in results)} day(s)')
        print(f'Number flags to read by hand: {sum(len(r["number_flags"]) for r in results)}')
        print(f'Lines the 105B fact checker removed: {sum(len(r["checker_removed"]) for r in results)}')


if __name__ == "__main__":
    main()
