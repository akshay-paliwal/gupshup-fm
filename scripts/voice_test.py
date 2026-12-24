"""Hear the pilot as a cast (host, Papa's quote, Mummy's howler), or compare voices.

    python scripts/voice_test.py --cast                  # the pilot with the cast in audio.py
    python scripts/voice_test.py v4:shubh_enhi_ads v3:ritu   # every line in each voice

Each speaker is MODEL:NAME, where MODEL is v4 (bulbul:v4-flash) or v3 (bulbul:v3).
Writes samples/<name>/full.wav plus one file per line. Costs roughly ₹0.70 per run.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gupshup import sarvam
from gupshup.audio import (DELIVERIES, EXPRESSIVE_MODEL, QUOTE_VOICES, Voice, howler_ramp,
                              join_wavs, speak, voice_for)

# (who says it, delivery, text)
LINES = [
    ("host", "breaking", "Breaking news! गाजर का हलवा dinner से पहले ही आधा गायब!"),
    ("host", "host", "पापा का बयान आया है:"),
    ("papa", "excuse", "मैंने तो बस एक चम्मच खाया!"),
    ("host", "deadpan", "चम्मच का size अभी पता नहीं चला है।"),
    ("host", "host", "और अब... रिया। तीन दिन। कोई voice note नहीं। मम्मी, mic आपका है।"),
    ("mummy", "howler", "रिया!"),
    ("mummy", "howler", "तीन दिन!"),
    ("mummy", "howler", "तीन दिन से एक voice note नहीं!"),
    ("mummy", "howler", "Online दिखती हो..."),
    ("mummy", "howler", "पर माँ को? माँ को दिखती नहीं हो?!"),
    ("mummy", "soft", "अच्छा सुनो... बस एक voice note भेज दो, बेटा। आवाज़ सुननी है।"),
]

MEMBER_VOICES = {"papa": QUOTE_VOICES["male"]}
MODELS = {"v4": "bulbul:v4-flash", "v3": "bulbul:v3", "x": EXPRESSIVE_MODEL}  # x = expressive (beta)
OUT_DIR = Path(__file__).resolve().parent.parent / "samples"


def render(folder: Path, pick_voice) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    clips = []
    n_bursts = sum(1 for _, delivery, _ in LINES if delivery == "howler")
    burst = 0
    for i, (role, delivery, text) in enumerate(LINES, 1):
        if delivery == "howler":
            settings = howler_ramp(burst, n_bursts)
            burst += 1
        else:
            settings = DELIVERIES[delivery]
        wav = speak(text, pick_voice(role), settings)
        (folder / f"{i:02d}_{role}_{delivery}.wav").write_bytes(wav)
        clips.append((wav, settings.pause_before))
    out = folder / "full.wav"
    out.write_bytes(join_wavs(clips))
    return out


def main() -> None:
    args = sys.argv[1:]
    if args == ["--cast"]:
        jobs = [("cast", lambda role: voice_for(role, MEMBER_VOICES))]
    elif args:
        jobs = []
        for spec in args:
            model_key, name = spec.split(":", 1)
            voice = Voice(MODELS[model_key], name)
            jobs.append((f"{model_key}_{name}", lambda role, v=voice: v))
    else:
        sys.exit(__doc__)

    for name, pick_voice in jobs:
        try:
            print(f"ok    {name:28s} -> {render(OUT_DIR / name, pick_voice)}")
        except sarvam.SarvamError as e:
            print(f"FAIL  {name:28s} {e}")


if __name__ == "__main__":
    main()
