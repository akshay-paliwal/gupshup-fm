"""Gupshup FM web app.

    uvicorn gupshup.app:app --reload --port 8000
"""

import datetime as dt
import re
import secrets
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select

from . import history, sarvam
from .db import Episode, Fact, Group, Member, Session, VoiceNote
from .facts import extract_facts
from .languages import LANGUAGES
from .translate import translate_script
from .pipeline import make_script, render_audio
from .storage import count_use, load_audio, over_cap, save_audio, to_mp3

MAX_NOTE_BYTES = 2_000_000  # a 25-second browser recording is far smaller than this

app = FastAPI(title="Gupshup FM")


@app.middleware("http")
async def always_fresh_page(request, call_next):
    """Browsers must re-check the page on every visit, so nobody sees a stale version."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class NewGroup(BaseModel):
    name: str


class NewMember(BaseModel):
    name: str
    spoken_name: str
    gender: str


class TypedNote(BaseModel):
    member_id: int
    text: str
    day: dt.date | None = None


class EpisodeRequest(BaseModel):
    day: dt.date | None = None
    audio: bool = False


def _group(session, slug: str) -> Group:
    group = session.scalar(select(Group).where(Group.slug == slug))
    if not group:
        raise HTTPException(404, "No group with that link")
    return group


def _member(session, group: Group, member_id: int) -> Member:
    member = session.get(Member, member_id)
    if not member or member.group_id != group.id:
        raise HTTPException(404, "That member is not in this group")
    return member


def _save_note(session, member: Member, day: dt.date, transcript: str,
               audio_path: str | None, language: str | None) -> dict:
    """Store a note and its facts. Sensitive facts are stored but not approved for air."""
    note = VoiceNote(member_id=member.id, day=day, transcript=transcript,
                     audio_path=audio_path, language=language)
    session.add(note)
    session.flush()
    facts = extract_facts(member.name, transcript, day.isoformat())
    for f in facts:
        session.add(Fact(note_id=note.id, member_id=member.id, day=day, text=f["text"],
                         topic=f["topic"], mood=f["mood"], quote=f["quote"], promise=f["promise"],
                         promise_date=f["promise_date"], sensitive=f["sensitive"]))
    session.commit()
    return {"note_id": note.id, "transcript": transcript, "facts": facts}


@app.post("/api/groups")
def create_group(body: NewGroup):
    with Session() as s:
        slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:24] or "group"
        slug = f"{slug}-{secrets.token_hex(2)}"
        s.add(Group(slug=slug, name=body.name.strip()[:80]))
        s.commit()
        return {"slug": slug}


@app.get("/api/groups/{slug}")
def get_group(slug: str, day: dt.date | None = None):
    day = day or dt.date.today()
    with Session() as s:
        group = _group(s, slug)
        notes = s.scalars(select(VoiceNote).join(Member).where(
            Member.group_id == group.id, VoiceNote.day == day).order_by(VoiceNote.id)).all()
        episodes = s.scalars(select(Episode).where(Episode.group_id == group.id)
                             .order_by(Episode.day.desc(), Episode.id.desc())).all()
        return {
            "name": group.name, "slug": group.slug, "day": day.isoformat(),
            "members": [{"id": m.id, "name": m.name, "spoken_name": m.spoken_name,
                         "gender": m.gender} for m in group.members],
            "notes": [{"id": n.id, "member": n.member.name, "transcript": n.transcript,
                       "has_audio": bool(n.audio_path)} for n in notes],
            "episodes": [{"id": e.id, "day": e.day.isoformat(), "script": e.script,
                          "has_audio": bool(e.audio_path)} for e in episodes],
            "memory": history.memory_board(s, group, day),
        }


@app.post("/api/groups/{slug}/members")
def add_member(slug: str, body: NewMember):
    if body.gender not in ("male", "female"):
        raise HTTPException(400, "gender must be male or female (it picks the impression voice)")
    with Session() as s:
        group = _group(s, slug)
        member = Member(group_id=group.id, name=body.name.strip()[:40],
                        spoken_name=(body.spoken_name.strip() or body.name.strip())[:40],
                        gender=body.gender)
        s.add(member)
        s.commit()
        return {"id": member.id}


@app.post("/api/groups/{slug}/notes")
async def upload_note(slug: str, member_id: int = Form(...), file: UploadFile = File(...),
                      day: dt.date | None = Form(None)):
    """A recorded voice note: save the audio, transcribe with Saaras, extract facts."""
    data = await file.read()
    if not data or len(data) > MAX_NOTE_BYTES:
        raise HTTPException(400, "Voice notes must be under 25 seconds")
    day = day or dt.date.today()
    with Session() as s:
        group = _group(s, slug)
        member = _member(s, group, member_id)
        suffix = Path(file.filename or "note.webm").suffix or ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:  # Saaras wants a file
            tmp.write(data)
            tmp.flush()
            try:
                stt = sarvam.transcribe(tmp.name)
            except sarvam.SarvamError as e:
                raise HTTPException(502, f"Transcription failed: {e}")
        if not stt["transcript"].strip():
            raise HTTPException(400, "Couldn't hear anything in that note. Try again?")
        ref = save_audio(s, data, file.content_type or "audio/webm")
        return _save_note(s, member, day, stt["transcript"], ref, stt.get("language_code"))


@app.post("/api/groups/{slug}/notes/text")
def typed_note(slug: str, body: TypedNote):
    """A typed note, for testing and for anyone who can't record right now."""
    if not body.text.strip():
        raise HTTPException(400, "The note is empty")
    with Session() as s:
        group = _group(s, slug)
        member = _member(s, group, body.member_id)
        return _save_note(s, member, body.day or dt.date.today(), body.text.strip()[:600], None, None)


@app.post("/api/groups/{slug}/episodes")
def make_episode(slug: str, body: EpisodeRequest):
    """Today's episode from today's notes. Audio only when asked, because voices cost credits."""
    day = body.day or dt.date.today()
    with Session() as s:
        group = _group(s, slug)
        members = {m.id: m for m in group.members}
        rows = s.scalars(select(Fact).where(Fact.member_id.in_(members), Fact.day == day)
                         .order_by(Fact.note_id, Fact.id)).all()
        rows = [f for f in rows if not f.sensitive or f.approved]
        if not rows:
            raise HTTPException(400, "No voice notes for this day yet")
        for kind in ("episode", "voice") if body.audio else ("episode",):
            if msg := over_cap(s, kind, slug):
                raise HTTPException(429, msg)
        today = [{"id": f"F{i}", "member": members[f.member_id].name, "text": f.text,
                  "quote": f.quote, "mood": f.mood, "topic": f.topic}
                 for i, f in enumerate(rows, 1)]
        names = {m.name: m.spoken_name for m in members.values()}
        fmap = {f"F{i}": f for i, f in enumerate(rows, 1)}
        # Silence reminders arrive on Dec 27; until then nobody is marked quiet.
        try:
            recalls, hmap = history.prepare(s, group, day, today, fmap)
            lines, report = make_script(today, recalls, [], day.isoformat(), names, set(names))
        except sarvam.SarvamError as e:
            s.rollback()
            raise HTTPException(502, f"Writing the episode failed: {e}")
        report["history"] = recalls
        report["aired_threads"] = history.record_aired(s, day, lines, hmap)
        episode = Episode(group_id=group.id, day=day, script=lines, report=report)
        count_use(s, "episode", slug)
        if body.audio:
            try:
                wav = render_audio(lines, {m.name: m.gender for m in members.values()})
            except sarvam.SarvamError as e:
                raise HTTPException(502, f"Voicing the episode failed: {e}")
            episode.audio_path = save_audio(s, to_mp3(wav), "audio/mpeg")
            count_use(s, "voice", slug)
        s.add(episode)
        s.commit()
        return {"id": episode.id, "script": lines, "has_audio": bool(episode.audio_path)}


@app.post("/api/episodes/{episode_id}/audio")
def voice_episode(episode_id: int):
    """Voice an episode whose script already exists, so the script is never paid for twice."""
    with Session() as s:
        episode = s.get(Episode, episode_id)
        if not episode:
            raise HTTPException(404, "No such episode")
        if episode.audio_path:
            return {"id": episode.id, "has_audio": True}
        group = s.get(Group, episode.group_id)
        if msg := over_cap(s, "voice", group.slug):
            raise HTTPException(429, msg)
        try:
            wav = render_audio(episode.script, {m.name: m.gender for m in group.members})
        except sarvam.SarvamError as e:
            raise HTTPException(502, f"Voicing the episode failed: {e}")
        episode.audio_path = save_audio(s, to_mp3(wav), "audio/mpeg")
        count_use(s, "voice", group.slug)
        s.commit()
        return {"id": episode.id, "has_audio": True}


@app.get("/api/languages")
def languages():
    return [{"code": c, "name": n, "native": native} for c, (n, native) in LANGUAGES.items()]


@app.get("/api/episodes/{episode_id}/translate")
def translate_episode(episode_id: int, lang: str):
    """The script in a listener's language. Each translation is stored, so it's paid for once."""
    if lang not in LANGUAGES:
        raise HTTPException(400, "Unsupported language")
    with Session() as s:
        episode = s.get(Episode, episode_id)
        if not episode:
            raise HTTPException(404, "No such episode")
        saved = (episode.report or {}).get("translations", {})
        if lang == "hi-IN":
            return {"lang": lang, "lines": [l["text"] for l in episode.script]}
        if lang not in saved:
            group = s.get(Group, episode.group_id)
            if msg := over_cap(s, "translate", group.slug):
                raise HTTPException(429, msg)
            count_use(s, "translate", group.slug)
            try:
                lines = translate_script([l["text"] for l in episode.script], lang)
            except sarvam.SarvamError as e:
                raise HTTPException(502, f"Translation failed: {e}")
            episode.report = {**(episode.report or {}), "translations": {**saved, lang: lines}}
            s.commit()
            saved = episode.report["translations"]
        return {"lang": lang, "lines": saved[lang]}


@app.get("/api/episodes/{episode_id}/audio")
def episode_audio(episode_id: int):
    with Session() as s:
        episode = s.get(Episode, episode_id)
        if not episode or not episode.audio_path:
            raise HTTPException(404, "This episode has no audio")
        data, mime = load_audio(s, episode.audio_path)
        return Response(data, media_type=mime, headers={"Cache-Control": "public, max-age=86400"})


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
