"""Who has gone quiet, and how loudly the station should say so. Pure code, no model calls:
the day counts and the once-per-silence rules must always be exact."""

import datetime as dt

MAX_CALLOUTS = 2        # quiet members called out per episode
WELCOME_AFTER = 3       # days of silence that earn a hero's welcome on return
SEVERITY = {"checkin": 5, "howler": 4, "plea": 3, "nudge": 2, "tease": 1}


def days_quiet(last_note: dt.date | None, joined: dt.date, today: dt.date) -> int:
    """Calendar days since the member's last note, or since they joined if they never sent one."""
    return max(0, (today - (last_note or joined)).days)


def level_for(days: int, done: set[str]) -> str | None:
    """The reminder for this many quiet days. `done` holds levels already aired in this silence.
    The howler and the sincere check-in air once per silence; after the check-in, nothing more."""
    if days <= 0:
        return None
    if days >= 5:
        return None if "checkin" in done else "checkin"
    if days >= 3 and "howler" not in done:
        return "howler"   # day 3, or day 4 if there was no episode on day 3
    if days == 4:
        return "plea"
    if days == 3:
        return "plea"     # the howler already aired this silence
    return "nudge" if days == 2 else "tease"


def quiet_members(members: list[dict], today: dt.date, limit: int = MAX_CALLOUTS) -> list[dict]:
    """members: [{name, joined, last_note, away_until, done, sent_today}].
    The members to call out today, most serious first, at most `limit`."""
    picked = []
    for m in members:
        if m["sent_today"] or (m["away_until"] and m["away_until"] >= today):
            continue
        days = days_quiet(m["last_note"], m["joined"], today)
        level = level_for(days, m["done"])
        if level:
            picked.append({"member": m["name"], "days": days, "level": level})
    picked.sort(key=lambda q: (-SEVERITY[q["level"]], -q["days"]))
    return picked[:limit]


def returning(members: list[dict], today: dt.date) -> list[dict]:
    """Members who sent a note today after a long silence: they get a hero's welcome."""
    back = []
    for m in members:
        if m["sent_today"]:
            gap = days_quiet(m["last_note"], m["joined"], today)  # last_note = before today
            if gap >= WELCOME_AFTER:
                back.append({"member": m["name"], "days": gap})
    return back
