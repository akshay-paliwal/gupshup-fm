"""Copy the checked demo family from the local database to another one (the live Supabase).

    TARGET_DATABASE_URL='postgresql://...' python scripts/copy_demo.py

Copies the exact rows (members, notes, facts, memory threads, reminders, episode and its
audio), so the live demo is the same episode that was reviewed locally. Any existing demo
family in the target is replaced. Makes no API calls.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session as OrmSession  # noqa: E402

from gupshup.db import (AudioFile, Base, Episode, Fact, Group, Member, Reminder, Session, Thread,  # noqa: E402
                        ThreadFact, VoiceNote)
from seed_demo import SLUG  # noqa: E402


def target_engine():
    url = os.environ.get("TARGET_DATABASE_URL", "").strip()
    if not url:
        sys.exit("Set TARGET_DATABASE_URL to the live database URL.")
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    return create_engine(url, pool_pre_ping=True)


def row(obj, **changes):
    """A copy of a row's columns without its id, with some values replaced."""
    data = {c.name: getattr(obj, c.key) for c in obj.__table__.columns if c.name != "id"}
    data.update(changes)
    return type(obj)(**data)


def main() -> None:
    target = target_engine()
    Base.metadata.create_all(target)
    with Session() as src, OrmSession(target) as dst:
        group = src.scalar(select(Group).where(Group.slug == SLUG))
        if not group:
            sys.exit("No demo family in the local database. Run scripts/seed_demo.py first.")

        old = dst.scalar(select(Group).where(Group.slug == SLUG))
        if old:  # replace the target's demo family
            ids = [m.id for m in dst.scalars(select(Member).where(Member.group_id == old.id))]
            for t in dst.scalars(select(Thread).where(Thread.group_id == old.id)):
                dst.delete(t)
            dst.flush()
            for model in (Reminder, Fact, VoiceNote):
                dst.query(model).filter(model.member_id.in_(ids)).delete(synchronize_session=False)
            dst.query(Episode).filter(Episode.group_id == old.id).delete(synchronize_session=False)
            dst.query(Member).filter(Member.group_id == old.id).delete(synchronize_session=False)
            dst.query(Group).filter(Group.id == old.id).delete(synchronize_session=False)
            dst.commit()

        new_group = row(group)
        dst.add(new_group)
        dst.flush()
        members, notes, facts = {}, {}, {}
        for m in src.scalars(select(Member).where(Member.group_id == group.id)):
            members[m.id] = row(m, group_id=new_group.id, user_id=None)
            dst.add(members[m.id])
        dst.flush()
        for n in src.scalars(select(VoiceNote).where(VoiceNote.member_id.in_(members))):
            notes[n.id] = row(n, member_id=members[n.member_id].id, audio_path=None)
            dst.add(notes[n.id])
        dst.flush()
        for f in src.scalars(select(Fact).where(Fact.member_id.in_(members))):
            facts[f.id] = row(f, note_id=notes[f.note_id].id, member_id=members[f.member_id].id)
            dst.add(facts[f.id])
        dst.flush()
        for t in src.scalars(select(Thread).where(Thread.group_id == group.id)):
            nt = row(t, group_id=new_group.id, member_id=members[t.member_id].id)
            dst.add(nt)
            dst.flush()
            for link in t.links:
                dst.add(ThreadFact(thread_id=nt.id, fact_id=facts[link.fact_id].id, day=link.day))
        for r in src.scalars(select(Reminder).where(Reminder.member_id.in_(members))):
            dst.add(row(r, member_id=members[r.member_id].id))
        copied_audio = 0
        for e in src.scalars(select(Episode).where(Episode.group_id == group.id)):
            audio = None
            if e.audio_path and e.audio_path.startswith("blob:"):
                blob = src.get(AudioFile, int(e.audio_path[5:]))
                new_blob = AudioFile(mime=blob.mime, data=blob.data)
                dst.add(new_blob)
                dst.flush()
                audio, copied_audio = f"blob:{new_blob.id}", copied_audio + 1
            dst.add(row(e, group_id=new_group.id, audio_path=audio))
        dst.commit()
        print(f"Copied the demo family: {len(members)} members, {len(notes)} notes, {len(facts)} facts, "
              f"{len(group.members) and len(list(src.scalars(select(Thread).where(Thread.group_id == group.id))))} "
              f"memory threads, {copied_audio} episode audio file(s).")
        print(f"Live at /?g={SLUG}")


if __name__ == "__main__":
    main()
