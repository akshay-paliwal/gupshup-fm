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


def test_number_check_catches_counts_not_in_facts():
    from radio_ghar.show import wrong_numbers
    facts = {"H2": {"text": "Akshay mentioned Maggi 4 times in two weeks."},
             "F1": {"text": "It was minus five degrees.", "quote": "मैंने तीन jacket पहनी"}}
    assert wrong_numbers({"text": "आज गिनती पाँच Maggi हो गई।", "fact_ids": ["H2"]}, facts) == {5}
    assert wrong_numbers({"text": "चार Maggi, दो हफ्ते।", "fact_ids": ["H2"]}, facts) == set()
    assert wrong_numbers({"text": "Minus five, तीन jacket।", "fact_ids": ["F1"]}, facts) == set()


def test_lead_in_without_its_quote_is_dropped():
    from radio_ghar.show import drop_dangling_leadins
    lines = [line(text="पापा का बयान आया है, सुनिए:"), line(text="और walk पर भी गए।"),
             line(text="छोटू का बयान:"), line(speaker="Chhotu", kind="quote")]
    texts = [l["text"] for l in drop_dangling_leadins(lines)]
    assert texts == ["और walk पर भी गए।", "छोटू का बयान:", "..."]


def test_number_check_allows_counting_the_cited_facts():
    from radio_ghar.show import wrong_numbers
    facts = {"F1": {"text": "Riya got a job."}, "F2": {"text": "Papa bought a new phone."}}
    assert wrong_numbers({"text": "घर में आज दो नई चीज़ें आईं।", "fact_ids": ["F1", "F2"]}, facts) == set()
    assert wrong_numbers({"text": "घर में आज तीन नई चीज़ें आईं।", "fact_ids": ["F1", "F2"]}, facts) == {3}
