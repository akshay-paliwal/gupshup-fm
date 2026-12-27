"""Thin client for the three Sarvam APIs Gupshup FM uses:
Saaras (speech to text), Sarvam 105B (chat) and Bulbul (text to speech)."""

import base64
import hashlib
import json
import os
from pathlib import Path

import requests

BASE_URL = "https://api.sarvam.ai"
STT_MODEL = "saaras:v4"
CHAT_MODEL = "sarvam-105b"     # facts, checks: where accuracy matters
WRITER_MODEL = "glm5.3"        # comedy writing and judging; also served by Sarvam
TTS_MODEL = "bulbul:v4-flash"


CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"


class SarvamError(RuntimeError):
    pass


def _spend_allowed(what: str) -> None:
    """With GUPSHUP_OFFLINE=1, uncached requests fail instead of spending credits."""
    if os.environ.get("GUPSHUP_OFFLINE") == "1":
        raise SarvamError(f"offline mode: {what} is not in the cache, so it would cost credits")


def _cache_path(kind: str, body: dict, suffix: str) -> Path:
    """Identical requests are answered from disk, so reruns don't spend credits."""
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
    return CACHE_DIR / kind / f"{digest}{suffix}"


def _load_dotenv() -> None:
    """Read KEY=VALUE lines from the project's .env without overriding real env vars."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _log_usage(model: str, purpose: str, usage: dict) -> None:
    """Append token counts per call to cache/usage.jsonl so spend is measured, not guessed."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(CACHE_DIR / "usage.jsonl", "a") as f:
        f.write(json.dumps({"model": model, "purpose": purpose, **usage}) + "\n")


def env(name: str, default: str | None = None) -> str | None:
    _load_dotenv()
    return os.environ.get(name, default)


def _headers() -> dict:
    _load_dotenv()
    key = os.environ.get("SARVAM_API_KEY")
    if not key:
        raise SarvamError("SARVAM_API_KEY is not set. Put it in gupshup-fm/.env")
    return {"api-subscription-key": key}


def _check(resp: requests.Response) -> dict:
    if resp.status_code != 200:
        raise SarvamError(f"{resp.status_code} from {resp.url}: {resp.text[:500]}")
    return resp.json()


AUDIO_TYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".webm": "audio/webm", ".ogg": "audio/ogg",
               ".opus": "audio/opus", ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".aac": "audio/aac",
               ".flac": "audio/flac", ".amr": "audio/amr"}


def _audio_type(path) -> str:
    """Saaras rejects uploads without a content type, so name it from the file extension."""
    return AUDIO_TYPES.get(Path(path).suffix.lower(), "application/octet-stream")


def transcribe(audio_path: str | Path, mode: str = "codemix", language_code: str = "unknown") -> dict:
    """Return {transcript, language_code, ...} for a voice note under 30 seconds."""
    with open(audio_path, "rb") as f:
        resp = requests.post(
            f"{BASE_URL}/speech-to-text",
            headers=_headers(),
            files={"file": (Path(audio_path).name, f, _audio_type(audio_path))},
            data={"model": STT_MODEL, "mode": mode, "language_code": language_code},
            timeout=60,
        )
    return _check(resp)


def chat_json(system: str, user: str, schema: dict, schema_name: str,
              max_tokens: int = 12000, temperature: float = 0.2,
              reasoning_effort: str | None = "low", model: str = CHAT_MODEL) -> dict:
    """Call a Sarvam-hosted chat model with a strict JSON schema and return the parsed object."""
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        },
    }
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    cached = _cache_path("chat", body, ".json")
    if cached.exists():
        return json.loads(cached.read_text())
    _spend_allowed(f"chat call '{schema_name}'")
    request = dict(body)
    for attempt in range(2):
        try:
            data = _check(requests.post(f"{BASE_URL}/v2/chat/completions",
                                        headers=_headers(), json=request, timeout=180))
        except requests.Timeout:
            if attempt:
                raise SarvamError("The model took too long to answer, twice. Try again in a minute.")
            continue  # one slow request shouldn't sink a whole episode
        except requests.ConnectionError as e:
            raise SarvamError(f"Couldn't reach Sarvam: {e}") from None
        _log_usage(model, schema_name, data.get("usage", {}))
        choice = data["choices"][0]
        content = (choice["message"].get("content") or "").strip()
        if content.startswith("```"):
            content = content.strip("`").removeprefix("json").strip()
        try:
            result = json.loads(content)
            break
        except json.JSONDecodeError as e:  # noqa: PERF203
            # Reasoning tokens count towards max_tokens, so a cut-off reply is the usual cause.
            error = f"Reply is not valid JSON ({e}, finish_reason={choice.get('finish_reason')}):\n{content[:800]}"
            if choice.get("finish_reason") == "length":
                request["max_tokens"] = body["max_tokens"] * 2  # it ran out mid-answer; give it room
    else:
        raise SarvamError(error)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(result, ensure_ascii=False))
    return result


def translate(text: str, target: str, source: str = "hi-IN", mode: str = "modern-colloquial") -> str:
    """Translate one line with Mayura. Casual spoken style suits a radio script."""
    body = {"input": text, "source_language_code": source, "target_language_code": target,
            "model": "mayura:v1", "mode": mode}
    cached = _cache_path("translate", body, ".json")
    if cached.exists():
        return json.loads(cached.read_text())["translated_text"]
    _spend_allowed("translation")
    data = _check(requests.post(f"{BASE_URL}/translate", headers=_headers(), json=body, timeout=60))
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"translated_text": data["translated_text"]}, ensure_ascii=False))
    return data["translated_text"]


def tts(text: str, speaker: str, model: str = TTS_MODEL, language_code: str = "hi-IN",
        pace: float = 1.0, pitch: float = 0.0, loudness: float = 1.0,
        temperature: float | None = 0.6, sample_rate: int = 24000) -> bytes:
    """Return WAV bytes for one line (max 2,500 characters)."""
    body = {
        "text": text,
        "language_code": language_code,
        "model": model,
        "speaker": speaker,
        "pace": pace,
        "pitch": pitch,
        "loudness": loudness,
        "speech_sample_rate": sample_rate,
        "output_audio_codec": "wav",
    }
    if temperature is not None:  # the expressive model ignores it, so it is left out there
        body["temperature"] = temperature
    cached = _cache_path("tts", body, ".wav")
    if cached.exists():
        return cached.read_bytes()
    _spend_allowed("text-to-speech")
    data = _check(requests.post(f"{BASE_URL}/text-to-speech",
                                headers=_headers(), json=body, timeout=60))
    wav = base64.b64decode(data["audios"][0])
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(wav)
    return wav
