"""Add line timings to episodes voiced before timings were saved, so the app can light up the
line being spoken. Rebuilt from the cached voice clips: no credits.

    python scripts/add_timings.py                                      # the local database
    TARGET_DATABASE_URL='postgresql://...' python scripts/add_timings.py   # also the live one

Timings are worked out from the local copy of each episode, then written to the episode with
the same station and day in the target database (the live demo is a copy of the local one).
"""

import os
import sys
from pathlib import Path

os.environ["GUPSHUP_OFFLINE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session as OrmSession  # noqa: E402

from gupshup.db import Episode, Group, Session  # noqa: E402
from gupshup.pipeline import render_audio_timed  # noqa: E402
from gupshup.sarvam import SarvamError  # noqa: E402
from copy_demo import target_engine  # noqa: E402


def main() -> None:
    timings = {}  # (slug, day) -> starts
    with Session() as s:
        for ep in s.scalars(select(Episode).where(Episode.audio_path.is_not(None))):
            group = s.get(Group, ep.group_id)
            if not ep.script:  # nothing to time
                continue
            if (ep.report or {}).get("starts"):
                timings[(group.slug, ep.day)] = ep.report["starts"]
                continue
            try:
                _, starts = render_audio_timed(ep.script, {m.name: m.gender for m in group.members})
            except SarvamError:
                print(f"skipped {group.slug} {ep.day}: its voice clips are not cached")
                continue
            ep.report = {**(ep.report or {}), "starts": starts}
            timings[(group.slug, ep.day)] = starts
            print(f"local  {group.slug} {ep.day}: {len(starts)} lines, last starts at {starts[-1]}s")
        s.commit()

    if os.environ.get("TARGET_DATABASE_URL"):
        with OrmSession(target_engine()) as dst:
            for (slug, day), starts in timings.items():
                group = dst.scalar(select(Group).where(Group.slug == slug))
                ep = group and dst.scalar(select(Episode).where(Episode.group_id == group.id, Episode.day == day,
                                                                Episode.audio_path.is_not(None)))
                if ep and len(ep.script) == len(starts):
                    ep.report = {**(ep.report or {}), "starts": starts}
                    print(f"live   {slug} {day}: timings added")
            dst.commit()


if __name__ == "__main__":
    main()
