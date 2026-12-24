import io
import wave

import pytest

from gupshup.audio import join_wavs


def make_wav(n_frames: int, rate: int = 24000, value: int = 1000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(value.to_bytes(2, "little", signed=True) * n_frames)
    return out.getvalue()


def test_join_adds_pauses_between_clips():
    joined = join_wavs([(make_wav(100), 0.0), (make_wav(200), 0.5)])
    with wave.open(io.BytesIO(joined)) as w:
        assert w.getframerate() == 24000
        assert w.getnframes() == 100 + 12000 + 200


def test_join_rejects_mismatched_sample_rates():
    with pytest.raises(ValueError):
        join_wavs([(make_wav(10, rate=24000), 0), (make_wav(10, rate=22050), 0)])


def test_tags_added_for_expressive_model_and_stripped_for_others():
    from gupshup import audio
    d = audio.DELIVERIES["howler"]
    plain = audio.Voice("bulbul:v4-flash", "x")
    assert audio.prepare_text("<shout>रिया! [SIGH]", plain, d) == ("रिया!", d.temperature)
    if audio.EXPRESSIVE_MODEL:
        pro = audio.Voice(audio.EXPRESSIVE_MODEL, "x")
        assert audio.prepare_text("रिया!", pro, d) == ("<shout>रिया!", None)
