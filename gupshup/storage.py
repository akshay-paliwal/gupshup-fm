"""Audio storage and the daily spending caps.

Audio goes into the database (see AudioFile) so it survives restarts on free hosting.
Episodes are stored as MP3: about a quarter of the size of WAV, so they load fast on phones."""

import datetime as dt
import os
import subprocess
from pathlib import Path

from sqlalchemy import select

from .db import AudioFile, DailyUsage

# Paid actions allowed per day, across all groups and per group. Override with env vars.
CAPS = {
    "episode": (int(os.environ.get("GUPSHUP_DAILY_EPISODES", 12)), 3),
    "voice": (int(os.environ.get("GUPSHUP_DAILY_VOICINGS", 8)), 2),
    "translate": (int(os.environ.get("GUPSHUP_DAILY_TRANSLATIONS", 40)), 10),
}


def save_audio(session, data: bytes, mime: str) -> str:
    blob = AudioFile(mime=mime, data=data)
    session.add(blob)
    session.flush()
    return f"blob:{blob.id}"


def load_audio(session, ref: str) -> tuple[bytes, str]:
    """Audio bytes and type for a stored reference: "blob:<id>" or, for older rows, a file path."""
    if ref.startswith("blob:"):
        blob = session.get(AudioFile, int(ref[5:]))
        return blob.data, blob.mime
    path = Path(ref)
    mime = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".webm": "audio/webm"}.get(path.suffix, "application/octet-stream")
    return path.read_bytes(), mime


def to_mp3(wav: bytes, bitrate: str = "96k") -> bytes:
    """WAV -> MP3 with the ffmpeg binary bundled by imageio-ffmpeg (no system ffmpeg needed)."""
    import imageio_ffmpeg
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
                             "-b:a", bitrate, "-f", "mp3", "pipe:1"], input=wav, capture_output=True, check=True)
    return result.stdout


def over_cap(session, kind: str, scope: str, today: dt.date | None = None) -> str | None:
    """A friendly message if today's cap for this action is used up, else None."""
    today = today or dt.date.today()
    total_cap, group_cap = CAPS[kind]
    if scope.startswith("sample-") and kind == "voice":
        group_cap = 1  # guests' sample stations: one voiced show each
    counts = {u.scope: u.count for u in session.scalars(
        select(DailyUsage).where(DailyUsage.day == today, DailyUsage.kind == kind,
                                 DailyUsage.scope.in_(["all", scope])))}
    if counts.get(scope, 0) >= group_cap:
        return f"This group has used today's {kind} limit ({group_cap}). Come back tomorrow!"
    if counts.get("all", 0) >= total_cap:
        return f"The station has hit today's {kind} limit. It resets at midnight."
    return None


def count_use(session, kind: str, scope: str, today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    for sc in ("all", scope):
        row = session.scalar(select(DailyUsage).where(DailyUsage.day == today, DailyUsage.kind == kind,
                                                      DailyUsage.scope == sc))
        if row:
            row.count += 1
        else:
            session.add(DailyUsage(day=today, kind=kind, scope=sc, count=1))
