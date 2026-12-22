"""Hear the pilot lines in several Bulbul voices, so you can pick the host and Mummy.

    python scripts/voice_test.py                       # default candidates
    python scripts/voice_test.py v4:shubh_enhi_ads v3:ritu

Each speaker is MODEL:NAME, where MODEL is v4 (bulbul:v4-flash) or v3 (bulbul:v3).
Writes samples/<speaker>/full.wav (all lines joined with pauses) plus one file
per line. Costs roughly ₹0.70 per speaker.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radio_ghar import sarvam
from radio_ghar.audio import DELIVERIES, join_wavs

LINES = [
    ("breaking", "Breaking news! गाजर का हलवा dinner से पहले ही आधा गायब!"),
    ("host", "पापा का बयान आया है:"),
    ("excuse", "मैंने तो बस एक चम्मच खाया!"),
    ("deadpan", "चम्मच का size अभी पता नहीं चला है।"),
    ("howler", "रियाआआ! तीन दिन! Online दिखती हो, पर माँ को दिखती नहीं हो?!"),
    ("soft", "अच्छा सुनो... बस एक voice note भेज दो, बेटा। आवाज़ सुननी है।"),
]

DEFAULT_SPEAKERS = ["v4:shubh_enhi_ads", "v4:ishita_hi_ads", "v3:ritu", "v3:aditya"]
MODELS = {"v4": "bulbul:v4-flash", "v3": "bulbul:v3"}
OUT_DIR = Path(__file__).resolve().parent.parent / "samples"


def render(spec: str) -> None:
    model_key, name = spec.split(":", 1)
    folder = OUT_DIR / f"{model_key}_{name}"
    folder.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, (tag, text) in enumerate(LINES, 1):
        d = DELIVERIES[tag]
        wav = sarvam.tts(text, speaker=name, model=MODELS[model_key],
                         pace=d.pace, pitch=d.pitch, loudness=d.loudness)
        (folder / f"{i:02d}_{tag}.wav").write_bytes(wav)
        clips.append((wav, d.pause_before))
    (folder / "full.wav").write_bytes(join_wavs(clips))
    print(f"ok    {spec:28s} -> {folder / 'full.wav'}")


def main() -> None:
    for spec in sys.argv[1:] or DEFAULT_SPEAKERS:
        try:
            render(spec)
        except sarvam.SarvamError as e:
            print(f"FAIL  {spec:28s} {e}")


if __name__ == "__main__":
    main()
