"""Voice acting: who says each line (the cast), how they say it (the delivery),
and stitching the clips together.

Joining is done with the standard-library wave module, so no ffmpeg is needed
as long as every clip shares one sample rate and format (we always ask Bulbul
for 24 kHz WAV)."""

import io
import re
import wave
from dataclasses import dataclass

from . import sarvam
from .languages import script_language

SAMPLE_RATE = 24000

# Sarvam's latest TTS model (beta) supports emotion and sound tags. Its model id is
# kept out of the code, as the beta terms ask: set GUPSHUP_EXPRESSIVE_TTS_MODEL in .env.
# When it is not set, everything falls back to the public models below.
EXPRESSIVE_MODEL = sarvam.env("GUPSHUP_EXPRESSIVE_TTS_MODEL")
TAG = re.compile(r"</?(happy|sad|angry|fear|confused|lust|whisper|shout)>|\[(LAUGH|CRY|SIGH|COUGH)\]")


@dataclass(frozen=True)
class Delivery:
    pace: float
    pitch: float
    loudness: float
    pause_before: float  # seconds of silence before the line
    temperature: float = 0.6  # higher = more expressive, less predictable
    emotion: str = ""  # emotion tag for the expressive model, e.g. "<shout>"


@dataclass(frozen=True)
class Voice:
    model: str
    speaker: str


# First guesses from the build spec. Tune by ear with scripts/voice_test.py.
DELIVERIES = {
    "host": Delivery(pace=1.0, pitch=0.0, loudness=1.0, pause_before=0.3),
    "breaking": Delivery(pace=1.15, pitch=0.05, loudness=1.3, pause_before=0.5, emotion="<happy>"),
    "excuse": Delivery(pace=1.35, pitch=0.15, loudness=0.9, pause_before=0.2, emotion="<confused>"),
    "deadpan": Delivery(pace=0.85, pitch=-0.05, loudness=1.0, pause_before=0.7),
    # Picked in howler_lab (variant 4). Write howlers as short bursts, one per line;
    # howler_ramp() makes each burst a little faster and louder than the last.
    "howler": Delivery(pace=1.2, pitch=0.1, loudness=2.0, pause_before=0.15, temperature=0.9,
                       emotion="<shout>"),
    "reminder": Delivery(pace=1.05, pitch=0.05, loudness=1.4, pause_before=0.5),
    "soft": Delivery(pace=0.85, pitch=0.0, loudness=0.8, pause_before=1.0),
}

# The station's regulars. Mummy voices every reminder and howler.
CAST = {
    "host": Voice("bulbul:v4-flash", "shubh_enhi_ads"),
    "mummy": Voice("bulbul:v4-flash", "ishita_hi_ads"),
}

# The same roles on the expressive model. First picks from its catalogue; confirm by ear.
EXPRESSIVE_CAST = {"host": "aryaman_hi_ads", "mummy": "roopa_hi_recovery"}
EXPRESSIVE_QUOTE_VOICES = {"male": "ashok_hi_character", "female": "shalini_hi_social"}
if EXPRESSIVE_MODEL:
    CAST = {role: Voice(EXPRESSIVE_MODEL, s) for role, s in EXPRESSIVE_CAST.items()}

# Impression voices for quoting a member, picked so they differ from the host
# and Mummy. A member's own voice (set at signup) overrides these.
QUOTE_VOICES = {
    "male": Voice("bulbul:v3", "aditya"),
    "female": Voice("bulbul:v3", "ritu"),
}
if EXPRESSIVE_MODEL:
    QUOTE_VOICES = {g: Voice(EXPRESSIVE_MODEL, s) for g, s in EXPRESSIVE_QUOTE_VOICES.items()}


def voice_for(role: str, member_voices: dict[str, Voice] | None = None) -> Voice:
    """Resolve a script line's speaker: 'host', 'mummy', or a member's name."""
    key = role.lower()
    if key in CAST:
        return CAST[key]
    if member_voices and key in member_voices:
        return member_voices[key]
    raise KeyError(f"no voice cast for {role!r}")


def howler_ramp(i: int, n: int) -> Delivery:
    """Delivery for burst i of n: builds from the base howler to +0.15 pace, +0.5 loudness."""
    base = DELIVERIES["howler"]
    step = i / (n - 1) if n > 1 else 0.0
    return Delivery(pace=base.pace + 0.15 * step, pitch=base.pitch,
                    loudness=min(base.loudness + 0.5 * step, 2.5),
                    # A dramatic beat before the first burst, quick gaps between the rest.
                    pause_before=0.8 if i == 0 else base.pause_before,
                    temperature=base.temperature, emotion=base.emotion)


def prepare_text(text: str, voice: Voice, d: Delivery) -> tuple[str, float | None]:
    """Add the delivery's emotion tag for the expressive model; strip tags for the others."""
    if EXPRESSIVE_MODEL and voice.model == EXPRESSIVE_MODEL:
        if d.emotion and not TAG.match(text):
            text = d.emotion + text
        return text, None  # temperature has no effect on the expressive model
    return TAG.sub("", text).strip(), d.temperature


# Bulbul v3 voices speak every supported language, so they voice quotes in other languages.
MULTILINGUAL_VOICES = {"male": Voice("bulbul:v3", "aditya"), "female": Voice("bulbul:v3", "ritu")}


def voice_in_language(voice: Voice, language: str, gender: str) -> Voice:
    """The cast's Hindi voices can't read Tamil or Bengali; swap in a multilingual voice."""
    if language in ("hi-IN", "en-IN") or voice.model == "bulbul:v3":
        return voice
    return MULTILINGUAL_VOICES[gender]


def speak(text: str, voice: Voice, delivery: str | Delivery, gender: str = "male") -> bytes:
    d = DELIVERIES[delivery] if isinstance(delivery, str) else delivery
    language = script_language(text)
    language = "hi-IN" if language == "en-IN" else language  # Hinglish lines read best as Hindi
    voice = voice_in_language(voice, language, gender)
    text, temperature = prepare_text(text, voice, d)
    return sarvam.tts(text, speaker=voice.speaker, model=voice.model, language_code=language,
                      pace=d.pace, pitch=d.pitch, loudness=d.loudness, temperature=temperature,
                      sample_rate=SAMPLE_RATE)


def join_wavs(clips: list[tuple[bytes, float]]) -> bytes:
    """Join (wav_bytes, pause_before_seconds) pairs into one WAV."""
    if not clips:
        raise ValueError("no clips to join")
    params = None
    frames = []
    for wav_bytes, pause in clips:
        with wave.open(io.BytesIO(wav_bytes)) as w:
            p = w.getparams()
            if params is None:
                params = p
            elif (p.nchannels, p.sampwidth, p.framerate) != (params.nchannels, params.sampwidth, params.framerate):
                raise ValueError(f"clip format {p} does not match {params}")
            silence_frames = int(pause * p.framerate)
            frames.append(b"\x00" * silence_frames * p.sampwidth * p.nchannels)
            frames.append(w.readframes(w.getnframes()))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(b"".join(frames))
    return out.getvalue()
