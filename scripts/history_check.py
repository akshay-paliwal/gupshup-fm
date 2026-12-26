"""Check the show's memory over three days with a fresh test family.

    python scripts/history_check.py            # memory only: facts, links, recalls (very cheap)
    python scripts/history_check.py --write    # also write day 3's episode (~8 credits)

Days 1 and 2 only update the memory (no episode is written), so they cost a few fact
extractions and one linker call each.
"""

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from gupshup import history  # noqa: E402
from gupshup.db import Fact, Group, Member, Session, Thread, VoiceNote  # noqa: E402
from gupshup.facts import extract_facts  # noqa: E402
from gupshup.pipeline import make_script  # noqa: E402

DAYS = {
    dt.date(2026, 12, 20): [
        ("Papa", "कल से मैं रोज़ सुबह walk पर जाऊँगा, पक्का। अब कोई बहाना नहीं।"),
        ("Chhotu", "आज cricket खेलते हुए मेरी ball शर्मा जी के घर में चली गई।"),
        ("Mummy", "आज मैंने गाजर का हलवा बनाया, सबको बहुत पसंद आया।"),
    ],
    dt.date(2026, 12, 21): [
        ("Chhotu", "आज फिर से ball शर्मा जी के आँगन में चली गई। उन्होंने वापस नहीं दी।"),
        ("Riya", "कल मेरा interview है, बहुत nervous हूँ।"),
    ],
    dt.date(2026, 12, 22): [
        ("Chhotu", "आज फिर ball शर्मा जी की खिड़की के पास गिरी। अब मेरे पास कोई ball नहीं बची।"),
        ("Riya", "Interview बहुत अच्छा गया! उन्होंने कहा अगले हफ्ते बताएँगे।"),
        ("Papa", "आज walk पर गया था, पर रास्ते में समोसे की दुकान आ गई तो दो समोसे खा लिए।"),
    ],
}
CAST = [("Mummy", "मम्मी", "female"), ("Papa", "पापा", "male"), ("Chhotu", "छोटू", "male"), ("Riya", "रिया", "female")]


def main() -> None:
    write = "--write" in sys.argv
    with Session() as s:
        group = Group(slug=f"history-check-{dt.datetime.now():%H%M%S}", name="History Check Family")
        s.add(group)
        s.flush()
        members = {}
        for name, spoken, gender in CAST:
            members[name] = Member(group_id=group.id, name=name, spoken_name=spoken, gender=gender)
            s.add(members[name])
        s.flush()

        for day, notes in DAYS.items():
            rows = []
            for name, text in notes:
                note = VoiceNote(member_id=members[name].id, day=day, transcript=text)
                s.add(note)
                s.flush()
                for f in extract_facts(name, text, day.isoformat()):
                    fact = Fact(note_id=note.id, member_id=members[name].id, day=day, text=f["text"],
                                topic=f["topic"], mood=f["mood"], quote=f["quote"], promise=f["promise"],
                                promise_date=f["promise_date"], sensitive=f["sensitive"])
                    s.add(fact)
                    rows.append(fact)
            s.flush()
            rows = [f for f in rows if not f.sensitive]
            today = [{"id": f"F{i}", "member": next(n for n, m in members.items() if m.id == f.member_id),
                      "text": f.text, "quote": f.quote, "mood": f.mood, "topic": f.topic}
                     for i, f in enumerate(rows, 1)]
            fmap = {f"F{i}": f for i, f in enumerate(rows, 1)}
            recalls, hmap = history.prepare(s, group, day, today, fmap)

            print(f"\n=== {day:%a %d %b} ===")
            for f in today:
                print(f"  {f['id']} {f['member']:7s} {f['text']}")
            print("  memory now:")
            for t in s.scalars(select(Thread).where(Thread.group_id == group.id)):
                days = sorted({l.day for l in t.links})
                print(f"    [{t.kind:9s}] {t.title}  · days: {len(days)}" + ("  (closed)" if t.closed else ""))
            print("  recalled for this episode:")
            for r in recalls:
                print(f"    {r['id']} {r['text']}")

            if write and day == max(DAYS):
                names = {n: m.spoken_name for n, m in members.items()}
                lines, report = make_script(today, recalls, [], day.isoformat(), names, set(names))
                aired = history.record_aired(s, day, lines, hmap)
                print("\n  EPISODE (day 3):")
                for l in lines:
                    who = f"{l['speaker']} (own words)" if l.get("kind") == "quote" else l["speaker"]
                    print(f"    {who:18s} {l['text']}   ({','.join(l['fact_ids'])})")
                used = sorted({i for l in lines for i in l["fact_ids"] if i.startswith("H")})
                print(f"  history used in the script: {used or 'none'}; threads marked aired: {aired}")
        s.commit()
        print(f"\nGroup saved as ?g={group.slug}")


if __name__ == "__main__":
    main()
