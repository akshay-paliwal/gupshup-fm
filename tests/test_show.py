from radio_ghar.show import check_script


def line(speaker="host", kind="news", fact_ids=("F1",)):
    return {"speaker": speaker, "delivery": "host", "kind": kind, "text": "...", "fact_ids": list(fact_ids)}


def test_clean_script_passes():
    lines = [line(kind="intro", fact_ids=()), line(), line(speaker="Papa", fact_ids=("F2",))]
    assert check_script(lines, {"F1", "F2"}, {"Papa"}) == []


def test_flags_made_up_ids_unknown_speakers_and_uncited_news():
    lines = [line(fact_ids=("F9",)), line(speaker="Sharma ji"), line(kind="joke", fact_ids=())]
    problems = check_script(lines, {"F1"}, {"Papa"})
    assert len(problems) == 3


def test_facts_cleaner_drops_placeholders_and_invented_quotes():
    from radio_ghar.facts import _clean
    transcript = "मैंने तो बस दो   चम्मच खाया"
    facts = [
        {"text": "...", "quote": "..."},
        {"text": "Papa ate two spoons.", "quote": "मैंने तो बस दो चम्मच खाया"},
        {"text": "Papa ate the whole box.", "quote": "मैंने पूरा डिब्बा खाया"},
    ]
    kept = _clean(facts, transcript)
    assert [f["quote"] for f in kept] == ["मैंने तो बस दो चम्मच खाया", None]


def test_flags_missing_sender_early_reminder_and_repeated_quotes():
    today = [{"id": "F1", "member": "Papa"}, {"id": "F2", "member": "Chhotu"}]
    lines = [
        {"speaker": "mummy", "delivery": "reminder", "kind": "reminder", "text": "...", "fact_ids": ["Q1"]},
        {"speaker": "Papa", "delivery": "excuse", "kind": "news", "text": "...", "fact_ids": ["F1"]},
        {"speaker": "Papa", "delivery": "excuse", "kind": "news", "text": "...", "fact_ids": ["F1"]},
    ]
    problems = check_script(lines, {"F1", "F2", "Q1"}, {"Papa", "Chhotu"}, {"Papa", "Chhotu"}, today)
    assert any("Chhotu sent a note" in p for p in problems)
    assert any("after all the news" in p for p in problems)
    assert any("quoted 2 times" in p for p in problems)
