"""Compare howler versions side by side: settings, voices, and one-take vs short bursts.

    python scripts/howler_lab.py            # all variants
    python scripts/howler_lab.py 3 5        # only variants 3 and 5

Writes samples/howler/<n>_<name>.wav. Every variant ends with the same soft line.
Costs roughly ₹0.30 per variant.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radio_ghar import sarvam
from radio_ghar.audio import join_wavs

ONE_TAKE = "रियाआआ! तीन दिन! Online दिखती हो, पर माँ को दिखती नहीं हो?!"
# Same scolding as separate bursts, each a bit faster and louder than the last.
BURSTS = ["रियाआआ!", "तीन दिन!", "तीन दिन से एक voice note नहीं!",
          "Online दिखती हो...", "पर माँ को? माँ को दिखती नहीं हो?!"]
SOFT = "अच्छा सुनो... बस एक voice note भेज दो, बेटा। आवाज़ सुननी है।"

V4, V3 = "bulbul:v4-flash", "bulbul:v3"

# (name, model, speaker, pace, pitch, loudness, temperature, bursts?)
VARIANTS = [
    ("current", V4, "ishita_en_stories", 1.1, 0.1, 2.5, 0.6, False),
    ("expressive", V4, "ishita_en_stories", 1.25, 0.15, 2.0, 0.95, False),
    ("bursts", V4, "ishita_en_stories", 1.15, 0.1, 1.8, 0.9, True),
    ("ishita_ads", V4, "ishita_hi_ads", 1.2, 0.1, 2.0, 0.9, True),
    ("v3_priya", V3, "priya", 1.2, 0.1, 2.0, 0.9, True),
    ("v3_neha", V3, "neha", 1.2, 0.1, 2.0, 0.9, True),
    ("v3_kavya", V3, "kavya", 1.2, 0.1, 2.0, 0.9, True),
    ("v3_pooja", V3, "pooja", 1.2, 0.1, 2.0, 0.9, True),
]

OUT_DIR = Path(__file__).resolve().parent.parent / "samples" / "howler"


def render(n, name, model, speaker, pace, pitch, loudness, temperature, bursts) -> Path:
    def say(text, pace, pitch, loudness, temperature):
        return sarvam.tts(text, speaker=speaker, model=model, pace=pace, pitch=pitch,
                          loudness=min(loudness, 2.5), temperature=temperature)

    clips = []
    if bursts:
        for i, text in enumerate(BURSTS):
            step = i / (len(BURSTS) - 1)  # 0 -> 1 across the bursts
            clips.append((say(text, pace + 0.15 * step, pitch, loudness + 0.5 * step, temperature),
                          0.0 if i == 0 else 0.15))
    else:
        clips.append((say(ONE_TAKE, pace, pitch, loudness, temperature), 0.0))
    clips.append((say(SOFT, 0.85, 0.0, 0.8, 0.6), 1.0))
    out = OUT_DIR / f"{n}_{name}.wav"
    out.write_bytes(join_wavs(clips))
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    picks = {int(a) for a in sys.argv[1:]}
    for n, variant in enumerate(VARIANTS, 1):
        if picks and n not in picks:
            continue
        try:
            print(f"ok    {n} {variant[0]:12s} -> {render(n, *variant)}")
        except sarvam.SarvamError as e:
            print(f"FAIL  {n} {variant[0]:12s} {e}")


if __name__ == "__main__":
    main()
