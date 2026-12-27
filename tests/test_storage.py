import datetime as dt
import io
import wave

from gupshup.db import Session
from gupshup.storage import count_use, load_audio, over_cap, save_audio, to_mp3


def make_wav(seconds=1.0, rate=24000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x00\x10" * int(seconds * rate))
    return out.getvalue()


def test_mp3_is_much_smaller_than_wav():
    wav = make_wav(2.0)
    mp3 = to_mp3(wav)
    assert mp3[:3] == b"ID3" or mp3[0] == 0xFF
    assert len(mp3) < len(wav) / 3


def test_audio_round_trips_through_the_database():
    with Session() as s:
        ref = save_audio(s, b"fake-audio", "audio/webm")
        assert ref.startswith("blob:")
        assert load_audio(s, ref) == (b"fake-audio", "audio/webm")
        s.rollback()


def test_caps_stop_a_group_after_its_daily_limit():
    day = dt.date(2001, 1, 1)  # a day no real usage is recorded on
    with Session() as s:
        assert over_cap(s, "voice", "test-group", day) is None
        count_use(s, "voice", "test-group", day)
        count_use(s, "voice", "test-group", day)
        s.flush()
        assert "limit" in over_cap(s, "voice", "test-group", day)
        assert over_cap(s, "voice", "another-group", day) is None
        s.rollback()
