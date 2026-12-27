import datetime as dt

from gupshup.silence import days_quiet, level_for, quiet_members, returning

TODAY = dt.date(2026, 12, 27)


def ago(n):
    return TODAY - dt.timedelta(days=n)


def member(name, last=None, joined=20, away=None, done=(), sent_today=False):
    return {"name": name, "joined": ago(joined), "last_note": ago(last) if last is not None else None,
            "away_until": away, "done": set(done), "sent_today": sent_today}


def test_days_count_from_last_note_or_joining():
    assert days_quiet(ago(3), ago(20), TODAY) == 3
    assert days_quiet(None, ago(2), TODAY) == 2


def test_levels_climb_day_by_day():
    assert [level_for(d, set()) for d in range(0, 7)] == [None, "tease", "nudge", "howler", "howler", "checkin", "checkin"]


def test_howler_and_checkin_air_once_per_silence():
    assert level_for(3, {"howler"}) == "plea"
    assert level_for(4, {"howler"}) == "plea"
    assert level_for(6, {"checkin"}) is None


def test_away_members_and_todays_senders_are_left_alone():
    picked = quiet_members([member("Riya", last=3, away=ago(-2)), member("Papa", last=4, sent_today=True)], TODAY)
    assert picked == []


def test_at_most_two_callouts_most_serious_first():
    picked = quiet_members([member("A", last=1), member("B", last=3), member("C", last=6), member("D", last=2)], TODAY)
    assert [(q["member"], q["level"]) for q in picked] == [("C", "checkin"), ("B", "howler")]


def test_hero_welcome_after_three_quiet_days():
    back = returning([member("Bunty", last=4, sent_today=True), member("Riya", last=1, sent_today=True)], TODAY)
    assert back == [{"member": "Bunty", "days": 4}]
