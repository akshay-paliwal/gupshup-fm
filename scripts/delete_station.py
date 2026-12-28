"""Delete one station and everything in it (members, notes, facts, memory, episodes, audio).

    TARGET_DATABASE_URL='postgresql://...' python scripts/delete_station.py live-check-4999
    TARGET_DATABASE_URL='postgresql://...' python scripts/delete_station.py live-check-4999 --delete

Without --delete it only lists what would be removed. This cannot be undone.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session as OrmSession  # noqa: E402

from gupshup.db import AudioFile, Episode, Fact, Group, Member, Reminder, Thread, VoiceNote  # noqa: E402
from copy_demo import target_engine  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    slug, really = sys.argv[1], "--delete" in sys.argv
    with OrmSession(target_engine()) as s:
        group = s.scalar(select(Group).where(Group.slug == slug))
        if not group:
            sys.exit(f"No station with slug {slug!r}.")
        if group.public:
            sys.exit("That is the public demo station; not deleting it.")
        ids = [m.id for m in s.scalars(select(Member).where(Member.group_id == group.id))]
        notes = s.scalars(select(VoiceNote).where(VoiceNote.member_id.in_(ids))).all()
        episodes = s.scalars(select(Episode).where(Episode.group_id == group.id)).all()
        blobs = [int(x.audio_path[5:]) for x in [*notes, *episodes] if (x.audio_path or "").startswith("blob:")]
        threads = s.scalars(select(Thread).where(Thread.group_id == group.id)).all()
        print(f"Station: {group.name!r} ({slug})")
        print(f"  members:  {', '.join(m.name for m in group.members) or '-'}")
        print(f"  notes {len(notes)}, episodes {len(episodes)}, memory threads {len(threads)}, audio files {len(blobs)}")
        if not really:
            print("Nothing deleted. Run again with --delete to remove all of this.")
            return
        for t in threads:
            s.delete(t)  # their ThreadFact links go with them
        s.flush()
        for model in (Reminder, Fact, VoiceNote):
            s.query(model).filter(model.member_id.in_(ids)).delete(synchronize_session=False)
        s.query(Episode).filter(Episode.group_id == group.id).delete(synchronize_session=False)
        s.query(AudioFile).filter(AudioFile.id.in_(blobs)).delete(synchronize_session=False)
        s.query(Member).filter(Member.group_id == group.id).delete(synchronize_session=False)
        s.query(Group).filter(Group.id == group.id).delete(synchronize_session=False)
        s.commit()
        print("Deleted.")


if __name__ == "__main__":
    main()
