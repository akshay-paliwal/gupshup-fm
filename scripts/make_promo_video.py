"""The ~2 minute submission video: an animated walk through the app, with the host narrating
(out/promo/n_*.wav, voiced once from scripts/promo/narration.json; v_akshay_note.wav is the
member's note in the impression voice) and real excerpts of the demo episode. Everything is rendered here: no screen recording.

    python scripts/make_promo_video.py             # out/gupshup-fm-promo.mp4
    python scripts/make_promo_video.py --preview 0 30   # just seconds 0-30, quickly

Needs google-chrome and ffmpeg. Makes no API calls.
"""

import argparse
import array
import base64
import json
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import websocket  # websocket-client

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from gupshup.db import Episode, Group, Session  # noqa: E402
from gupshup.storage import load_audio  # noqa: E402

PROMO = ROOT / "scripts" / "promo"
OUT = ROOT / "out" / "promo"
RATE = 24000
FPS = 30
W, H = 1280, 720

# (scene, what it plays). Narration keys refer to out/promo/n_<key>.wav; numbers are lines of
# the demo episode. lead/tail are seconds of animation before and after the audio.
SCENES = [
    ("hook", {"lines": [20], "lead": 0.5, "tail": 0.4}),
    ("problem", {"narration": "problem", "lead": 0.3, "tail": 0.5}),
    ("title", {"narration": "title", "lead": 0.2, "tail": 0.6}),
    # the voice note itself plays while the phone records it, then the narration
    ("notes", {"pre": "v_akshay_note", "pre_gap": 0.6, "narration": "notes", "lead": 0.5, "tail": 0.9}),
    ("pipeline", {"narration": "pipeline", "lead": 0.3, "tail": 0.9}),
    ("onair", {"lines": [6, 7, 9, 13, 14], "lead": 0.8, "tail": 0.5}),
    ("board", {"narration": "board", "lead": 0.3, "tail": 0.8}),
    ("howler", {"narration": "howler", "lines": [20, 21, 24, 25], "lead": 0.3, "tail": 0.6}),
    ("share", {"narration": "share", "lead": 0.5, "tail": 0.9}),
    ("end", {"narration": "end", "lead": 0.3, "tail": 2.5}),
]
GAP = 0.25  # silence between episode excerpts


def read_wav(path_or_bytes) -> array.array:
    import io
    src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes
    with wave.open(src) as w:
        assert w.getframerate() == RATE and w.getnchannels() == 1 and w.getsampwidth() == 2
        return array.array("h", w.readframes(w.getnframes()))


def episode_audio() -> tuple[array.array, list[dict], list[float]]:
    with Session() as s:
        group = s.scalar(select(Group).where(Group.slug == "demo-sharma-parivaar"))
        ep = s.scalar(select(Episode).where(Episode.group_id == group.id, Episode.audio_path.is_not(None)))
        data, _ = load_audio(s, ep.audio_path)
        script, starts = ep.script, ep.report["starts"]
    with tempfile.NamedTemporaryFile(suffix=".mp3") as f:
        f.write(data)
        f.flush()
        wav = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f.name, "-ac", "1", "-ar", str(RATE),
                              "-f", "wav", "-"], capture_output=True, check=True).stdout
    return read_wav(wav), script, starts


def build() -> tuple[dict, array.array]:
    """Lay out the scenes on one timeline and mix the audio to match."""
    ep, script, starts = episode_audio()
    subs = json.loads((PROMO / "subtitles.json").read_text())
    total_end = len(ep) / RATE
    timeline, mix, t = {"scenes": [], "lines": [], "subtitles": []}, array.array("h"), 0.0

    def place(samples: array.array, at: float) -> None:
        start = int(at * RATE)
        if len(mix) < start + len(samples):
            mix.extend([0] * (start + len(samples) - len(mix)))
        for i, v in enumerate(samples):
            mix[start + i] = max(-32768, min(32767, mix[start + i] + v))

    for name, spec in SCENES:
        scene = {"name": name, "start": round(t, 3)}
        cursor = t + spec["lead"]
        if key := spec.get("pre"):
            clip = read_wav(str(OUT / f"{key}.wav"))
            place(clip, cursor)
            scene["pre"] = [round(cursor, 3), round(cursor + len(clip) / RATE, 3)]
            timeline["subtitles"].append({"start": scene["pre"][0], "end": scene["pre"][1], "text": subs["clips"][key]})
            cursor += len(clip) / RATE + spec.get("pre_gap", 0.5)
        if key := spec.get("narration"):
            voice = read_wav(str(OUT / f"n_{key}.wav"))
            place(voice, cursor)
            length = len(voice) / RATE
            scene["narration"] = [round(cursor, 3), round(cursor + length, 3)]
            timeline["subtitles"].append({"start": round(cursor, 3), "end": round(cursor + length, 3),
                                          "text": subs["narration"][key]})
            cursor += length + (0.5 if spec.get("lines") else 0)
        for i in spec.get("lines", []):
            a = starts[i]
            b = starts[i + 1] - 0.1 if i + 1 < len(starts) else total_end
            clip = ep[int(a * RATE):int(b * RATE)]
            place(clip, cursor)
            line = script[i]
            timeline["lines"].append({"scene": name, "i": i, "start": round(cursor, 3),
                                      "end": round(cursor + len(clip) / RATE, 3), "text": line["text"],
                                      "speaker": line["speaker"], "kind": line.get("kind"),
                                      "delivery": line["delivery"]})
            timeline["subtitles"].append({"start": round(cursor, 3), "end": round(cursor + len(clip) / RATE, 3),
                                          "text": subs["lines"][str(i)]})
            cursor += len(clip) / RATE + GAP
        t = cursor + spec["tail"]
        scene["end"] = round(t, 3)
        timeline["scenes"].append(scene)
    timeline["length"] = round(t, 3)
    mix.extend([0] * (int(t * RATE) - len(mix)))
    return timeline, mix


class Chrome:
    """Headless Chrome driven over the DevTools protocol: seek the page, take a screenshot."""

    def __init__(self, url: str):
        self.proc = subprocess.Popen(
            ["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio",
             f"--window-size={W},{H}", "--remote-debugging-port=9333", "--user-data-dir=" + tempfile.mkdtemp(),
             url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import urllib.request
        for _ in range(50):
            try:
                tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json").read())
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:  # noqa: BLE001 - Chrome is still starting
                time.sleep(0.2)
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], max_size=None)
        self.n = 0
        self.call("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)
        for _ in range(50):  # fonts and the timeline script
            if self.eval("window.ready === true"):
                break
            time.sleep(0.2)

    def call(self, method: str, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                return msg.get("result", {})

    def eval(self, expr: str):
        return self.call("Runtime.evaluate", expression=expr, returnByValue=True)["result"].get("value")

    def frame(self, t: float) -> bytes:
        self.eval(f"seek({t:.4f})")
        return base64.b64decode(self.call("Page.captureScreenshot", format="jpeg", quality=92)["data"])

    def close(self):
        self.ws.close()
        self.proc.terminate()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", nargs=2, type=float, metavar=("FROM", "TO"))
    args = parser.parse_args()
    timeline, mix = build()
    OUT.mkdir(parents=True, exist_ok=True)
    page = OUT / "promo.html"
    page.write_text((PROMO / "promo.html").read_text().replace("/*TIMELINE*/null", json.dumps(timeline, ensure_ascii=False)))
    audio = OUT / "promo.wav"
    with wave.open(str(audio), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(mix.tobytes())

    t0, t1 = args.preview or (0.0, timeline["length"])
    out = ROOT / "out" / ("promo_preview.mp4" if args.preview else "gupshup-fm-promo.mp4")
    ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS),
                           "-i", "-", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(audio),
                           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                           "-preset", "veryfast", "-c:a", "aac", "-b:a", "160k", "-shortest",
                           "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    chrome = Chrome(page.as_uri())
    try:
        n = int((t1 - t0) * FPS)
        for k in range(n):
            ff.stdin.write(chrome.frame(t0 + k / FPS))
            if k % (FPS * 10) == 0:
                print(f"  {t0 + k / FPS:5.1f}s / {t1:.1f}s", flush=True)
    finally:
        chrome.close()
        ff.stdin.close()
        ff.wait()
    print(json.dumps({"video": str(out), "seconds": round(t1 - t0, 1), "scenes": [
        (s["name"], s["start"], s["end"]) for s in timeline["scenes"]]}))


if __name__ == "__main__":
    main()
