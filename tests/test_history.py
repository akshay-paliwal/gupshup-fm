import datetime as dt

from gupshup.history import choose_recalls, recall_text

MON, THU = dt.date(2026, 12, 21), dt.date(2026, 12, 24)


def thread(**kw):
    base = {"id": 1, "kind": "recurring", "started_on": MON, "due_on": None, "last_aired_on": None,
            "days": 1, "linked_today": False, "closed": False}
    return {**base, **kw}


def test_running_joke_text_has_exact_count():
    text = recall_text("recurring", "Chhotu's ball goes into Sharma ji's house", "Chhotu", MON, THU,
                       days=3, linked_today=True, first_fact="...")
    assert "3 different days, counting today" in text


def test_promise_text_says_when():
    text = recall_text("promise", "", "Papa", MON, THU, days=1, linked_today=False,
                       first_fact="Papa will walk every day.")
    assert text == "On Monday (3 days ago), Papa promised: Papa will walk every day."


def test_threads_that_continued_today_come_first_most_repeated_first():
    picked = choose_recalls([thread(id=1, linked_today=True, days=2),
                             thread(id=2, linked_today=True, days=4),
                             thread(id=3, kind="promise", started_on=MON)], THU)
    assert [t["id"] for t in picked] == [2, 1, 3]


def test_promise_waits_until_due_and_rests_after_airing():
    not_due = thread(kind="promise", started_on=dt.date(2026, 12, 23))           # 1 day old, no date
    aired = thread(id=2, kind="promise", last_aired_on=dt.date(2026, 12, 23))    # aired yesterday
    due = thread(id=3, kind="promise", due_on=THU)
    assert [t["id"] for t in choose_recalls([not_due, aired, due], THU)] == [3]


def test_todays_new_threads_and_closed_threads_are_not_history():
    picked = choose_recalls([thread(id=1, started_on=THU, linked_today=True),
                             thread(id=2, closed=True, linked_today=True)], THU)
    assert picked == []


def test_at_most_three_recalls():
    many = [thread(id=i, linked_today=True, days=2) for i in range(6)]
    assert len(choose_recalls(many, THU)) == 3


def test_similar_titles():
    from gupshup.history import similar_titles
    assert similar_titles("Chhotu's cricket ball goes into Sharma ji's house",
                          "Chhotu's ball going into Sharma ji's house again")
    assert not similar_titles("Chhotu's cricket ball goes into Sharma ji's house", "Riya's upcoming interview")


def test_board_cards_get_funny_status_from_the_data():
    from gupshup.history import board_card
    score = board_card("recurring", "Chhotu's ball", "Chhotu", MON, THU, days=3, acted=True,
                       closed=False, last_aired_on=None)
    assert score["section"] == "score" and score["count"] == 3 and "Hat-trick" in score["line"]
    pending = board_card("promise", "walk daily", "Papa", MON, THU, days=1, acted=False,
                         closed=False, last_aired_on=None)
    assert pending["stamp"] == "PENDING" and "Day 3" in pending["line"]
    acted = board_card("promise", "walk daily", "Papa", MON, THU, days=2, acted=True,
                       closed=False, last_aired_on=None)
    assert acted["stamp"] == "KUCH HUA HAI"
    resting = board_card("recurring", "Chhotu's ball", "Chhotu", MON, THU, days=4, acted=True,
                         closed=False, last_aired_on=dt.date(2026, 12, 23))
    assert "Aaram" in resting["line"]


def test_one_memory_per_person_before_anyone_gets_a_second():
    picked = choose_recalls([thread(id=1, member_id="papa", kind="promise", started_on=MON),
                             thread(id=2, member_id="papa", kind="promise", started_on=MON + dt.timedelta(days=1)),
                             thread(id=3, member_id="akshay", kind="promise", started_on=MON),
                             thread(id=4, member_id="chhotu", linked_today=True, days=5)], THU)
    assert [t["id"] for t in picked] == [4, 1, 3]


def test_one_note_with_two_similar_new_threads_pins_one_card(monkeypatch):
    import gupshup.history as history
    from gupshup.db import Fact, Group, Member, Session, Thread, VoiceNote
    from gupshup.stations import delete_group
    day = dt.date(2026, 12, 29)
    with Session() as s:
        g = Group(slug="test-dupe-threads", name="t")
        s.add(g)
        s.flush()
        m = Member(group_id=g.id, name="Akshay", spoken_name="अक्षय", gender="male")
        s.add(m)
        s.flush()
        n = VoiceNote(member_id=m.id, day=day, transcript="x")
        s.add(n)
        s.flush()
        facts = [Fact(note_id=n.id, member_id=m.id, day=day, text=t, topic="work", mood="neutral")
                 for t in ("Akshay started a RAG project.", "It will take 2 or 3 days.")]
        s.add_all(facts)
        s.flush()
        fmap = {"F1": facts[0], "F2": facts[1]}
        answers = [{"fact_id": f, "thread_id": None, "same_as_recent": [], "remember": "followup", "title": t}
                   for f, t in (("F1", "Akshay's RAG pipeline project"), ("F2", "Akshay's RAG pipeline project difficulty"))]
        monkeypatch.setattr(history.sarvam, "chat_json", lambda *a, **k: {"facts": answers})
        today = [{"id": k, "member": "Akshay", "text": f.text} for k, f in fmap.items()]
        try:
            history._link_today(s, g.id, today, fmap, {m.id: "Akshay"})
            assert len(s.query(Thread).filter_by(group_id=g.id).all()) == 1
        finally:
            delete_group(s, g)
            s.commit()
