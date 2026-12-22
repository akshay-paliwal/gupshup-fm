"""Voice acting: map delivery tags to Bulbul settings and stitch clips together.

Joining is done with the standard-library wave module, so no ffmpeg is needed
as long as every clip shares one sample rate and format (we always ask Bulbul
for 24 kHz WAV)."""

import io
import wave
from dataclasses import dataclass


@dataclass(frozen=True)
class Delivery:
    pace: float
    pitch: float
    loudness: float
    pause_before: float  # seconds of silence before the line


# First guesses from the build spec. Tune by ear with scripts/voice_test.py.
DELIVERIES = {
    "host": Delivery(pace=1.0, pitch=0.0, loudness=1.0, pause_before=0.3),
    "breaking": Delivery(pace=1.15, pitch=0.05, loudness=1.3, pause_before=0.5),
    "excuse": Delivery(pace=1.35, pitch=0.15, loudness=0.9, pause_before=0.2),
    "deadpan": Delivery(pace=0.85, pitch=-0.05, loudness=1.0, pause_before=0.7),
    "howler": Delivery(pace=1.3, pitch=0.15, loudness=1.8, pause_before=0.8),
    "soft": Delivery(pace=0.85, pitch=0.0, loudness=0.8, pause_before=1.0),
}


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
