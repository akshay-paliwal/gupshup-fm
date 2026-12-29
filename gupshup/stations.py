"""Creating sample stations for guests, and removing members and stations."""

import datetime as dt
import json
import secrets
from pathlib import Path

from sqlalchemy import select

from .db import AudioFile, Episode, Fact, Group, Member, Reminder, Thread, ThreadFact, VoiceNote

SAMPLE = json.loads((Path(__file__).resolve().parent.parent / "data" / "sample_family.json").read_text())
SAMPLE_HOURS = 24  # a guest's sample station deletes itself after a day


def _blob_ids(rows) -> list[int]:
    return [int(r.audio_path[5:]) for r in rows if (r.audio_path or "").startswith("blob:")]


def delete_member(session, member: Member) -> None:
    """Remove a member and everything they sent: notes, facts, memory and reminders."""
    notes = session.scalars(select(VoiceNote).where(VoiceNote.member_id == member.id)).all()
    fact_ids = session.scalars(select(Fact.id).where(Fact.member_id == member.id)).all()
    for t in session.scalars(select(Thread).where(Thread.member_id == member.id)):
        session.delete(t)  # their ThreadFact links go with them
    session.flush()
    session.query(ThreadFact).filter(ThreadFact.fact_id.in_(fact_ids)).delete(synchronize_session=False)
    session.query(Reminder).filter(Reminder.member_id == member.id).delete(synchronize_session=False)
    session.query(Fact).filter(Fact.member_id == member.id).delete(synchronize_session=False)
    session.query(VoiceNote).filter(VoiceNote.member_id == member.id).delete(synchronize_session=False)
    session.query(AudioFile).filter(AudioFile.id.in_(_blob_ids(notes))).delete(synchronize_session=False)
    session.delete(member)
    session.flush()


def delete_group(session, group: Group) -> None:
    """Remove a station and everything in it, episode audio included."""
    for m in list(group.members):
        delete_member(session, m)
    episodes = session.scalars(select(Episode).where(Episode.group_id == group.id)).all()
    session.query(AudioFile).filter(AudioFile.id.in_(_blob_ids(episodes))).delete(synchronize_session=False)
    session.query(Episode).filter(Episode.group_id == group.id).delete(synchronize_session=False)
    session.delete(group)
    session.flush()


def purge_expired(session) -> int:
    """Delete sample stations past their time. Returns how many went."""
    expired = session.scalars(select(Group).where(Group.expires_at.is_not(None),
                                                 Group.expires_at < dt.datetime.now())).all()
    for g in expired:
        delete_group(session, g)
    if expired:
        session.commit()
    return len(expired)


def create_sample(session, user_id: str, me: dict, day: dt.date) -> Group:
    """A private station with the sample family's notes for today already in, plus the guest.
    The facts are pre-written, so this makes no API calls."""
    group = Group(slug=f"sample-{secrets.token_hex(3)}", name=SAMPLE["name"],
                  expires_at=dt.datetime.now() + dt.timedelta(hours=SAMPLE_HOURS))
    session.add(group)
    session.flush()
    for person in SAMPLE["members"]:
        m = Member(group_id=group.id, name=person["name"], spoken_name=person["spoken_name"],
                   gender=person["gender"], joined_at=day)
        session.add(m)
        session.flush()
        note = VoiceNote(member_id=m.id, day=day, transcript=person["note"], language="hi-IN")
        session.add(note)
        session.flush()
        for f in person["facts"]:
            session.add(Fact(note_id=note.id, member_id=m.id, day=day, text=f["text"], topic=f["topic"],
                             mood=f["mood"], quote=f["quote"], promise=f["promise"], sensitive=False))
    session.add(Member(group_id=group.id, user_id=user_id, joined_at=day, **me))
    session.commit()
    return group
