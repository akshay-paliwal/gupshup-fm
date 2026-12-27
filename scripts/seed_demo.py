"""Create the public demo family: 7 days of notes (Dec 21-27) and a voiced day-7 episode.

    python scripts/seed_demo.py            # into the database in DATABASE_URL (or local SQLite)
    python scripts/seed_demo.py --reset    # delete an existing demo family first

Days 1-6 only build the show's memory (fact extraction and the linker, cheap Sarvam 105B
calls). Day 7 gets a full episode with voices. A second run with the same notes is served
almost entirely from the cache.
"""

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from gupshup import history  # noqa: E402
from gupshup.app import _silence_info, attach_past  # noqa: E402
from gupshup.db import Episode, Fact, Group, Member, Reminder, Session, VoiceNote  # noqa: E402
from gupshup.facts import extract_facts  # noqa: E402
from gupshup.pipeline import make_script, render_audio  # noqa: E402
from gupshup.silence import quiet_members, returning  # noqa: E402
from gupshup.storage import save_audio, to_mp3  # noqa: E402

SLUG = "demo-sharma-parivaar"
NAME = "Sharma Parivaar (demo)"
CAST = [("Mummy", "मम्मी", "female"), ("Papa", "पापा", "male"), ("Chhotu", "छोटू", "male"),
        ("Riya", "रिया", "female"), ("Akshay", "अक्षय", "male")]
D = lambda day: dt.date(2026, 12, day)
DAYS = {
    D(21): [("Papa", "कल से मैं रोज़ सुबह walk पर जाऊँगा, पक्का। इस बार कोई बहाना नहीं चलेगा।"),
            ("Chhotu", "आज cricket में मैंने छक्का मारा, ball सीधा शर्मा जी के घर में चली गई।"),
            ("Akshay", "यहाँ बहुत ठंड है, minus दो degree। Dinner में आज फिर Maggi बनाई।"),
            ("Mummy", "आज मैंने गाजर का हलवा बनाया। सबके लिए एक-एक कटोरी अलग रखी है।")],
    D(22): [("Riya", "परसों मेरा interview है, बहुत nervous हूँ।"),
            ("Papa", "आज walk पर गया था, पूरे बीस मिनट। रास्ते में शर्मा जी भी मिले।"),
            ("Akshay", "आज फिर Maggi। कल से पक्का दाल बनाना सीखूँगा।"),
            ("Mummy", "हलवे की कटोरियाँ गिनीं, एक कम है। पता नहीं किसने खाई।")],
    D(23): [("Chhotu", "आज फिर ball शर्मा जी के आँगन में चली गई। उन्होंने बोला अगली बार वापस नहीं देंगे।"),
            ("Papa", "आज walk पर गया, पर रास्ते में समोसे की दुकान आ गई तो दो समोसे खा लिए।"),
            ("Riya", "कल interview है। आज पूरा दिन तैयारी की।")],
    D(24): [("Riya", "Interview बहुत अच्छा गया! उन्होंने कहा अगले हफ्ते बताएँगे।"),
            ("Akshay", "आज दाल बनाने की कोशिश की, थोड़ी जल गई। फिर Maggi खाई।"),
            ("Mummy", "पापा कहते हैं walk रोज़ हो रही है। आज सुबह मैंने देखा, वो सोफे पर अखबार पढ़ रहे थे।")],
    D(25): [("Chhotu", "आज फिर ball शर्मा जी के घर चली गई। अब मेरे पास एक भी ball नहीं बची।"),
            ("Papa", "आज बारिश थी इसलिए walk नहीं हुई। कल से पक्का।"),
            ("Akshay", "आज Maggi नहीं खाई, pizza मँगाया। Progress है।")],
    D(26): [("Mummy", "आज बाज़ार गई, सब्ज़ी वाले से दस रुपये कम करवा लिए। पूरे मोहल्ले में बता दिया।"),
            ("Chhotu", "शर्मा जी ने आज मेरी तीनों balls वापस कर दीं! और शाम को खेलते हुए एक फिर से उनके घर चली गई।"),
            ("Papa", "आज सुबह आधे घंटे walk की। एक भी समोसा नहीं खाया।")],
    D(27): [("Papa", "आज लगातार दूसरे दिन walk की। आज मम्मी भी साथ चलीं।"),
            ("Akshay", "आज finally दाल बनाई, और जली भी नहीं! Video call पर मम्मी को दिखाई।"),
            ("Chhotu", "Balls वापस मिलते ही आज फिर एक ball शर्मा जी के घर चली गई।"),
            ("Mummy", "आज अक्षय ने दाल बना ली, मुझे अब तक यकीन नहीं हो रहा।")],
}


def main() -> None:
    with Session() as s:
        old = s.scalar(select(Group).where(Group.slug == SLUG))
        if old:
            if "--reset" not in sys.argv:
                sys.exit(f"Demo family already exists ({SLUG}). Run with --reset to recreate it.")
            ids = [m.id for m in old.members]
            for model in (Reminder, Fact, VoiceNote):
                s.query(model).filter(model.member_id.in_(ids)).delete(synchronize_session=False)
            from gupshup.db import Thread, ThreadFact
            for t in s.scalars(select(Thread).where(Thread.group_id == old.id)):
                s.delete(t)
            s.query(Episode).filter(Episode.group_id == old.id).delete(synchronize_session=False)
            s.query(Member).filter(Member.group_id == old.id).delete(synchronize_session=False)
            s.query(Group).filter(Group.id == old.id).delete(synchronize_session=False)
            s.commit()
            s.expire_all()

        group = Group(slug=SLUG, name=NAME, public=True, persona="मम्मी")
        s.add(group)
        s.flush()
        members = {n: Member(group_id=group.id, name=n, spoken_name=sp, gender=g, joined_at=D(20))
                   for n, sp, g in CAST}
        s.add_all(members.values())
        s.flush()

        last_day = max(DAYS)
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
            name_of = {m.id: n for n, m in members.items()}
            today = [{"id": f"F{i}", "member": name_of[f.member_id], "text": f.text, "quote": f.quote,
                      "mood": f.mood, "topic": f.topic} for i, f in enumerate(rows, 1)]
            fmap = {f"F{i}": f for i, f in enumerate(rows, 1)}
            recalls, hmap = history.prepare(s, group, day, today, fmap)
            print(f"{day:%a %d}: {len(today)} facts, {len(recalls)} recalls")

            if day == last_day:
                silence = _silence_info(s, group, day)
                quiet, welcomes = quiet_members(silence, day), returning(silence, day)
                attach_past(s, quiet, silence, day)
                names = {n: m.spoken_name for n, m in members.items()}
                lines, report = make_script(today, recalls, quiet, day.isoformat(), names, set(names),
                                            group.persona, welcomes)
                report.update(history=recalls, quiet=quiet, welcomes=welcomes,
                              aired_threads=history.record_aired(s, day, lines, hmap))
                ids = {m["name"]: m["id"] for m in silence}
                for q in quiet:
                    s.add(Reminder(member_id=ids[q["member"]], level=q["level"], day=day))
                wav = render_audio(lines, {n: m.gender for n, m in members.items()})
                episode = Episode(group_id=group.id, day=day, script=lines, report=report,
                                  audio_path=save_audio(s, to_mp3(wav), "audio/mpeg"))
                s.add(episode)
                print("\nRECALLED:", *[f"  {r['text']}" for r in recalls], sep="\n")
                print("QUIET:", quiet, "| WELCOMES:", welcomes)
                print("\nEPISODE:")
                for l in lines:
                    who = f"{l['speaker']} (own words)" if l.get("kind") == "quote" else l["speaker"]
                    print(f"  {who:18s} {l['text']}")
        s.commit()
        print(f"\nDemo family ready: /?g={SLUG}")


if __name__ == "__main__":
    main()
