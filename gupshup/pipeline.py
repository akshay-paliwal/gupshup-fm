"""The episode pipeline, shared by the web app and the scripts:
notes -> facts -> show script -> (optionally) audio."""

from .audio import DELIVERIES, QUOTE_VOICES, howler_ramp, join_wavs, speak, voice_for
from .facts import extract_facts
from .show import write_show


def facts_for_notes(notes: list[dict], date: str) -> list[dict]:
    """notes: [{member, text}] -> today's facts with ids F1, F2, ...
    Sensitive facts are held back until the member approves them."""
    today = []
    for note in notes:
        for fact in extract_facts(note["member"], note["text"], date):
            if fact["sensitive"]:
                continue
            today.append({"id": f"F{len(today) + 1}", "member": note["member"],
                          "text": fact["text"], "quote": fact["quote"], "mood": fact["mood"],
                          "topic": fact["topic"]})
    return today


def make_script(today: list[dict], history: list[dict], quiet: list[dict], date: str,
                names: dict[str, str], members: set[str], persona: str = "मम्मी",
                welcomes: list[dict] = ()) -> tuple[list[dict], dict]:
    quiet = [{"id": f"Q{i}", **q} for i, q in enumerate(quiet, 1)]
    return write_show(today, history, quiet, date, names, members, persona, welcomes)


def render_audio(lines: list[dict], genders: dict[str, str]) -> bytes:
    """Voice every line with the cast and join them. genders: member -> 'male' | 'female'."""
    member_voices = {m.lower(): QUOTE_VOICES[g] for m, g in genders.items()}
    n_bursts = sum(1 for l in lines if l["delivery"] == "howler")
    clips, burst = [], 0
    for line in lines:
        if line["delivery"] == "howler":
            settings = howler_ramp(burst, n_bursts)
            burst += 1
        else:
            settings = DELIVERIES[line["delivery"]]
        gender = genders.get(line["speaker"], "female" if line["speaker"].lower() == "mummy" else "male")
        clips.append((speak(line["text"], voice_for(line["speaker"], member_voices), settings, gender),
                      settings.pause_before))
    return join_wavs(clips)
