"""Turn a voiced episode into a demo video: title card, the notes that went in, then the
episode with each script line lighting up as it is spoken, then an end card.

    python scripts/make_demo_video.py 1            # episode id from the app database

Runs in offline mode: every voice clip must already be cached (it was, when the episode
was voiced), so this never spends credits. Needs google-chrome and ffmpeg.
"""

import html
import io
import json
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

os.environ["GUPSHUP_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from gupshup.audio import DELIVERIES, QUOTE_VOICES, howler_ramp, speak, voice_for  # noqa: E402
from gupshup.db import Episode, Group, Session, VoiceNote, Member  # noqa: E402
from gupshup.storage import load_audio  # noqa: E402

W, H = 1280, 720
TITLE_SECONDS, NOTES_SECONDS, END_SECONDS = 3.5, 6.0, 4.0
REPO = "github.com/akshay-paliwal/gupshup-fm"

STYLE = """
<link href="https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;700&family=Inter:wght@400;500;600&family=Noto+Sans+Devanagari:wght@400;600&display=swap" rel="stylesheet">
<style>
  body { margin: 0; width: %dpx; height: %dpx; overflow: hidden; background: #060608; color: #eef0ff;
    font-family: Inter, "Noto Sans Devanagari", sans-serif; }
  .frame { box-sizing: border-box; width: 100%%; height: 100%%; padding: 48px 72px; display: flex; flex-direction: column; }
  .brand { font: 700 34px "Baloo 2"; } .brand span { color: #7c5cff; }
  .onair { display: inline-block; font: 700 14px Inter; letter-spacing: .14em; padding: 5px 12px; border-radius: 8px;
    background: #ff3b6b; color: #fff; margin-left: 16px; vertical-align: 6px; }
  .top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 26px; }
  .sub { color: #9aa0c8; font-size: 20px; }
  .line { display: flex; gap: 22px; align-items: baseline; margin: 10px 0; font-size: 26px; line-height: 1.35;
    opacity: .28; transition: none; }
  .line.now { opacity: 1; font-size: 34px; }
  .line.done { opacity: .5; }
  .who { flex: 0 0 150px; text-align: right; font: 600 15px Inter; letter-spacing: .08em; text-transform: uppercase; color: #9aa0c8; }
  .quote .who, .quote .text { color: #ffb84d; } .mummy .who, .mummy .text { color: #ff5c8a; }
  .center { margin: auto; text-align: center; }
  .big { font: 700 92px "Baloo 2"; line-height: 1; } .big span { color: #7c5cff; }
  .tag { font-size: 30px; color: #c9cdf0; margin-top: 18px; }
  .note { background: #121219; border: 1px solid #24243a; border-radius: 18px; padding: 16px 22px; margin: 10px 0; font-size: 24px; }
  .note b { color: #9aa0c8; font: 600 15px Inter; letter-spacing: .08em; text-transform: uppercase; display: block; margin-bottom: 4px; }
  .arrow { color: #7c5cff; font: 700 26px Inter; margin-top: 14px; }
</style>""" % (W, H)


def page(body: str) -> str:
    return f"<!doctype html><html><head><meta charset='utf-8'>{STYLE}</head><body><div class='frame'>{body}</div></body></html>"


def title_card() -> str:
    return page("""<div class="center"><div class="big">Gupshup <span>FM</span></div>
      <div class="tag">Your family's own radio station.<br>Everyone sends a voice note. Every evening, one funny show.</div></div>""")


def notes_card(notes: list[tuple[str, str]]) -> str:
    items = "".join(f"<div class='note'><b>{html.escape(m)}</b>{html.escape(t)}</div>" for m, t in notes)
    return page(f"""<div class="top"><div class="brand">Gupshup <span>FM</span></div><div class="sub">Today's voice notes</div></div>
      {items}<div class="arrow">→ the host turns them into tonight's show</div>""")


def end_card() -> str:
    return page(f"""<div class="center"><div class="big">Gupshup <span>FM</span></div>
      <div class="tag">Real quotes. Real facts. One show a day.<br>
      Saaras · Sarvam 105B · GLM 5.3 · Sarvam's latest TTS model</div>
      <div class="sub" style="margin-top:28px">{REPO} · #SarvamYearEndHackathon</div></div>""")


def script_frame(lines: list[dict], now: int, group_name: str) -> str:
    start = max(0, min(now - 3, len(lines) - 8))  # keep the current line in view, ~8 lines shown
    rows = []
    for i, line in enumerate(lines[start:start + 8], start):
        quote = line.get("kind") == "quote"
        mummy = not quote and line["speaker"].lower() == "mummy"
        who = line["speaker"] if quote else ("Mummy" if mummy else "Host")
        state = "now" if i == now else "done" if i < now else ""
        cls = " ".join(c for c in (state, "quote" if quote else "", "mummy" if mummy else "") if c)
        rows.append(f"<div class='line {cls}'><div class='who'>{html.escape(who)}</div>"
                    f"<div class='text'>{html.escape(line['text'])}</div></div>")
    return page(f"""<div class="top"><div class="brand">Gupshup <span>FM</span><span class="onair">● ON AIR</span></div>
      <div class="sub">{html.escape(group_name)}</div></div>{''.join(rows)}""")


def line_timings(lines: list[dict], genders: dict[str, str]) -> tuple[list[tuple[float, float]], float]:
    """(start, end) of every spoken line, rebuilt exactly as render_audio joined the clips."""
    member_voices = {m.lower(): QUOTE_VOICES[g] for m, g in genders.items()}
    n_bursts = sum(1 for l in lines if l["delivery"] == "howler")
    t, burst, spans = 0.0, 0, []
    for line in lines:
        if line["delivery"] == "howler":
            settings = howler_ramp(burst, n_bursts)
            burst += 1
        else:
            settings = DELIVERIES[line["delivery"]]
        wav = speak(line["text"], voice_for(line["speaker"], member_voices), settings)
        with wave.open(io.BytesIO(wav)) as w:
            length = w.getnframes() / w.getframerate()
        t += settings.pause_before
        spans.append((t, t + length))
        t += length
    return spans, t


def render(html_text: str, out: Path) -> None:
    src = out.with_suffix(".html")
    src.write_text(html_text)
    subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--virtual-time-budget=3000", f"--window-size={W},{H}", f"--screenshot={out}",
                    f"file://{src}"], check=True, capture_output=True, timeout=60)


def main() -> None:
    episode_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    with Session() as s:
        ep = s.get(Episode, episode_id)
        if not ep or not ep.audio_path:
            sys.exit("That episode has no audio yet. Voice it in the app first.")
        group = s.get(Group, ep.group_id)
        genders = {m.name: m.gender for m in group.members}
        notes = [(n.member.name, n.transcript) for n in s.scalars(
            select(VoiceNote).join(Member).where(Member.group_id == group.id, VoiceNote.day == ep.day)
            .order_by(VoiceNote.id))]
        lines, name = ep.script, group.name
        audio_bytes, audio_mime = load_audio(s, ep.audio_path)

    spans, total = line_timings(lines, genders)
    out_dir = ROOT / "out"
    out_dir.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames = [(title_card(), TITLE_SECONDS), (notes_card(notes), NOTES_SECONDS)]
        for i, (start, end) in enumerate(spans):  # each line stays lit until the next one starts
            nxt = spans[i + 1][0] if i + 1 < len(spans) else total
            first = start if i else 0.0  # the first frame also covers the opening silence
            frames.append((script_frame(lines, i, name), nxt - first))
        frames.append((end_card(), END_SECONDS))

        listing = []
        for n, (html_text, seconds) in enumerate(frames):
            png = tmp / f"f{n:03d}.png"
            render(html_text, png)
            listing += [f"file '{png}'", f"duration {seconds:.3f}"]
        listing.append(f"file '{tmp / f'f{len(frames) - 1:03d}.png'}'")  # concat needs the last frame twice
        (tmp / "frames.txt").write_text("\n".join(listing))

        audio = tmp / ("episode.mp3" if audio_mime == "audio/mpeg" else "episode.wav")
        audio.write_bytes(audio_bytes)
        delay_ms = int((TITLE_SECONDS + NOTES_SECONDS) * 1000)
        length = TITLE_SECONDS + NOTES_SECONDS + total + END_SECONDS
        out = out_dir / f"demo_episode_{episode_id}.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(tmp / "frames.txt"), "-i", str(audio),
                        "-filter_complex", f"[1:a]adelay={delay_ms}|{delay_ms},apad[a]",
                        "-map", "0:v", "-map", "[a]", "-t", f"{length:.2f}",  # the concat demuxer overruns the last image
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)], check=True)
    print(json.dumps({"video": str(out), "seconds": round(TITLE_SECONDS + NOTES_SECONDS + total + END_SECONDS, 1),
                      "lines": len(lines)}))


if __name__ == "__main__":
    main()
