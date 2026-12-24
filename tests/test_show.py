from radio_ghar.show import _clean_text, check_script


def line(speaker="host", kind="host", fact_ids=("F1",), text="..."):
    return {"speaker": speaker, "delivery": "host", "kind": kind, "text": text, "fact_ids": list(fact_ids)}


def test_clean_script_passes():
    today = [{"id": "F1", "member": "Papa"}]
    lines = [line(kind="intro", fact_ids=()), line(), line(speaker="Papa", kind="quote")]
    assert check_script(lines, {"F1"}, {"Papa"}, {"Papa"}, today) == []


def test_flags_made_up_ids_unknown_speakers_and_spoken_ids():
    lines = [line(fact_ids=("F9",)), line(speaker="Sharma ji"), line(text="H1 से याद आया")]
    problems = check_script(lines, {"F1"}, {"Papa"})
    assert len(problems) == 3


def test_flags_missing_sender_and_repeated_quotes():
    today = [{"id": "F1", "member": "Papa"}, {"id": "F2", "member": "Chhotu"}]
    lines = [line(speaker="Papa", kind="quote"), line(speaker="Papa", kind="quote")]
    problems = check_script(lines, {"F1", "F2"}, {"Papa", "Chhotu"}, {"Papa", "Chhotu"}, today)
    assert any("Chhotu sent a note" in p for p in problems)
    assert any("quoted 2 times" in p for p in problems)


def test_clean_text_strips_copied_tags_ids_and_fixes_station():
    assert _clean_text("[host/breaking] खबर (F1, F2) Radio Ghar 98.0 पर") == "खबर Radio Ghar 98.3 पर"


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
