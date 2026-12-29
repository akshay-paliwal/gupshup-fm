"""Gupshup FM web app.

    uvicorn gupshup.app:app --reload --port 8000

Everyone signs in with an email code (Supabase). A group's notes, episodes and notice
board are visible only to its members; the demo family (Group.public) can be read by anyone.
"""

import datetime as dt
import re
import secrets
import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select

from . import history, sarvam
from .auth import SUPABASE_KEY, SUPABASE_URL, current_user, require_user
from .db import Episode, Fact, Group, Member, Reminder, Session, VoiceNote
from .silence import quiet_members, returning
from .facts import extract_facts
from .languages import LANGUAGES
from .stations import create_sample, delete_group, delete_member, purge_expired
from .pipeline import make_script, render_audio_timed
from .storage import count_use, load_audio, over_cap, save_audio, to_mp3
from .translate import translate_script

MAX_NOTE_BYTES = 2_000_000  # a 25-second browser recording is far smaller than this

app = FastAPI(title="Gupshup FM")


@app.middleware("http")
async def always_fresh_page(request, call_next):
    """Browsers must re-check the page on every visit, so nobody sees a stale version."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class Profile(BaseModel):
    name: str
    spoken_name: str = ""
    gender: str


class NewGroup(BaseModel):
    name: str
    me: Profile


class JoinRequest(BaseModel):
    claim_member_id: int | None = None
    me: Profile | None = None


class TypedNote(BaseModel):
    text: str
    day: dt.date | None = None
    for_member: int | None = None  # type it for someone without the app (Dadi)


class EpisodeRequest(BaseModel):
    day: dt.date | None = None
    audio: bool = False


class Settings(BaseModel):
    persona: str


class Away(BaseModel):
    days: int = 3


def _clean_profile(p: Profile) -> dict:
    if p.gender not in ("male", "female"):
        raise HTTPException(400, "Pick a male or female voice for your quotes")
    name = p.name.strip()[:40]
    if not name:
        raise HTTPException(400, "Please enter a name")
    return {"name": name, "spoken_name": (p.spoken_name.strip() or name)[:40], "gender": p.gender}


def _group(session, slug: str) -> Group:
    group = session.scalar(select(Group).where(Group.slug == slug))
    if group and _expired(group):  # a guest's sample station past its day
        delete_group(session, group)
        session.commit()
        group = None
    if not group:
        raise HTTPException(404, "No station with that link. Sample stations disappear after a day.")
    return group


def _membership(group: Group, user: dict | None) -> Member | None:
    if not user:
        return None
    return next((m for m in group.members if m.user_id == user["id"]), None)


def _member_or_403(group: Group, user: dict) -> Member:
    me = _membership(group, user)
    if not me:
        raise HTTPException(403, "Join this station first")
    return me


def _author(group: Group, user: dict, for_member: int | None) -> Member:
    """Who a note is from: you, or, in a sample station only, someone you're trying it out for."""
    me = _member_or_403(group, user)
    if not for_member or for_member == me.id:
        return me
    if not group.expires_at:  # real stations: everyone sends their own note, in their own voice
        raise HTTPException(403, "Recording for someone else is only for trying out a sample station")
    other = next((m for m in group.members if m.id == for_member), None)
    if not other or other.user_id:
        raise HTTPException(403, "You can only record for people who aren't on the app yet")
    return other


def _expired(group: Group) -> bool:
    return bool(group.expires_at and group.expires_at < dt.datetime.now())


def _can_read(group: Group, user: dict | None) -> bool:
    return group.public or _membership(group, user) is not None


def _silence_info(session, group: Group, day: dt.date) -> list[dict]:
    """Per member: last note before `day`, whether they sent one today, and reminders already
    aired in their current silence. Feeds the silence rules in silence.py."""
    info = []
    for m in group.members:
        days = session.scalars(select(VoiceNote.day).where(VoiceNote.member_id == m.id, VoiceNote.day <= day)).all()
        before = max((d for d in days if d < day), default=None)
        done = set(session.scalars(select(Reminder.level).where(
            Reminder.member_id == m.id, Reminder.day > (before or m.joined_at - dt.timedelta(days=1)),
            Reminder.day < day)).all())
        info.append({"id": m.id, "name": m.name, "joined": m.joined_at, "last_note": before,
                     "away_until": m.away_until, "done": done, "sent_today": day in days})
    return info


def attach_past(session, quiet: list[dict], silence: list[dict], day: dt.date, limit: int = 8) -> None:
    """Give each quiet member's reminder their own recent facts, so a howler is personal."""
    ids = {m["name"]: m["id"] for m in silence}
    for q in quiet:
        rows = session.scalars(select(Fact).where(Fact.member_id == ids[q["member"]], Fact.day < day,
                                                  Fact.sensitive.is_(False))
                               .order_by(Fact.day.desc(), Fact.id.desc()).limit(limit)).all()
        q["past"] = [{"member": q["member"], "text": f.text, "day": f.day.isoformat()} for f in reversed(rows)]


def _quiet_days(session, group: Group, day: dt.date) -> list[dict]:
    from .silence import days_quiet
    return [{"quiet_days": 0 if i["sent_today"] else days_quiet(i["last_note"], i["joined"], day)}
            for i in _silence_info(session, group, day)]


def _note_status(session, note: VoiceNote) -> str:
    """'ok' when the host can use the note, 'private' when all its news is held back as
    sensitive, 'empty' when nothing usable came out of it. Nobody is left out silently."""
    facts = session.scalars(select(Fact).where(Fact.note_id == note.id)).all()
    if any(not f.sensitive or f.approved for f in facts):
        return "ok"
    return "private" if facts else "empty"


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


# ---------- account ----------

@app.get("/api/config")
def config():
    """Public settings the page needs to start Supabase sign-in, plus the demo station."""
    with Session() as s:
        demo = s.scalar(select(Group).where(Group.public.is_(True)).order_by(Group.id))
        return {"supabase_url": SUPABASE_URL, "supabase_key": SUPABASE_KEY,
                "demo_slug": demo.slug if demo else None}


@app.get("/api/me")
def me(user: dict = Depends(require_user)):
    with Session() as s:
        purge_expired(s)
        rows = s.scalars(select(Member).where(Member.user_id == user["id"]).order_by(Member.id)).all()
        return {"email": user["email"], "guest": user.get("guest", False),
                "stations": [{"slug": m.group.slug, "name": m.group.name, "as": m.name,
                              "sample": m.group.expires_at is not None} for m in rows]}


# ---------- stations ----------

@app.post("/api/groups")
def create_group(body: NewGroup, user: dict = Depends(require_user)):
    if user.get("guest"):
        raise HTTPException(403, "Guests can try the sample family. Sign in with your email to start your own station.")
    profile = _clean_profile(body.me)
    name = body.name.strip()[:80]
    if not name:
        raise HTTPException(400, "Give your station a name")
    with Session() as s:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "station"
        slug = f"{slug}-{secrets.token_hex(2)}"
        group = Group(slug=slug, name=name)
        s.add(group)
        s.flush()
        s.add(Member(group_id=group.id, user_id=user["id"], **profile))
        s.commit()
        return {"slug": slug}


@app.post("/api/sample")
def start_sample(body: Profile, user: dict = Depends(require_user)):
    """A guest's own sample station: Papa's and Mummy's notes for today are already in, so they
    add theirs and make the show. It deletes itself after a day. Reuses the guest's open one."""
    me = _clean_profile(body)
    with Session() as s:
        purge_expired(s)
        mine = s.scalars(select(Group).join(Member).where(Member.user_id == user["id"],
                                                          Group.expires_at.is_not(None))).first()
        if mine:
            return {"slug": mine.slug}
        return {"slug": create_sample(s, user["id"], me, dt.date.today()).slug}


@app.get("/api/groups/{slug}")
def get_group(slug: str, request: Request, day: dt.date | None = None):
    day = day or dt.date.today()
    user = current_user(request)
    with Session() as s:
        group = _group(s, slug)
        me = _membership(group, user)
        if not _can_read(group, user):
            if not user:
                raise HTTPException(401, "Please sign in to open this station")
            # Signed in but not a member: just enough to join or claim a spot.
            return {"name": group.name, "slug": group.slug, "joined": False,
                    "unclaimed": [{"id": m.id, "name": m.name} for m in group.members if not m.user_id]}
        notes = s.scalars(select(VoiceNote).join(Member).where(
            Member.group_id == group.id, VoiceNote.day == day).order_by(VoiceNote.id)).all()
        episodes = s.scalars(select(Episode).where(Episode.group_id == group.id)
                             .order_by(Episode.day.desc(), Episode.id.desc())).all()
        return {
            "name": group.name, "slug": group.slug, "day": day.isoformat(), "joined": me is not None,
            "public": group.public, "me": me.id if me else None, "persona": group.persona,
            "expires_at": group.expires_at.isoformat(timespec="minutes") if group.expires_at else None,
            "my_away_until": me.away_until.isoformat() if me and me.away_until and me.away_until >= day else None,
            "members": [{"id": m.id, "name": m.name, "spoken_name": m.spoken_name, "gender": m.gender,
                         "has_account": bool(m.user_id), "quiet_days": q["quiet_days"]}
                        for m, q in zip(group.members, _quiet_days(s, group, day))],
            "notes": [{"id": n.id, "member": n.member.name, "transcript": n.transcript,
                       "has_audio": bool(n.audio_path), "status": _note_status(s, n)} for n in notes],
            "episodes": [{"id": e.id, "day": e.day.isoformat(), "script": e.script,
                          "has_audio": bool(e.audio_path), "starts": (e.report or {}).get("starts")}
                         for e in episodes],
            "memory": history.memory_board(s, group, day),
        }


@app.post("/api/groups/{slug}/join")
def join_group(slug: str, body: JoinRequest, user: dict = Depends(require_user)):
    """Join with an invite link: claim a member someone added for you, or add yourself."""
    with Session() as s:
        group = _group(s, slug)
        if group.public:
            raise HTTPException(403, "The demo station is read-only. Start your own!")
        if _membership(group, user):
            return {"ok": True}
        if body.claim_member_id:
            m = s.get(Member, body.claim_member_id)
            if not m or m.group_id != group.id or m.user_id:
                raise HTTPException(409, "That spot is already taken")
            m.user_id = user["id"]
        elif body.me:
            s.add(Member(group_id=group.id, user_id=user["id"], **_clean_profile(body.me)))
        else:
            raise HTTPException(400, "Choose a spot or tell us your name")
        s.commit()
        return {"ok": True}


@app.post("/api/groups/{slug}/members")
def add_member(slug: str, body: Profile, user: dict = Depends(require_user)):
    """Add someone who isn't on the app yet (Dadi). They can claim the spot when they sign in."""
    with Session() as s:
        group = _group(s, slug)
        _member_or_403(group, user)
        member = Member(group_id=group.id, **_clean_profile(body))
        s.add(member)
        s.commit()
        return {"id": member.id}


@app.delete("/api/groups/{slug}/members/{member_id}")
def remove_member(slug: str, member_id: int, user: dict = Depends(require_user)):
    """Take someone without an account out of the station, with their notes. People who have
    signed in can't be removed by others."""
    with Session() as s:
        group = _group(s, slug)
        me = _member_or_403(group, user)
        target = next((m for m in group.members if m.id == member_id), None)
        if not target:
            raise HTTPException(404, "No such member")
        if target.id == me.id or target.user_id:
            raise HTTPException(403, "You can only remove people who aren't on the app yet")
        delete_member(s, target)
        s.commit()
        return {"ok": True}


@app.post("/api/groups/{slug}/settings")
def station_settings(slug: str, body: Settings, user: dict = Depends(require_user)):
    """Who scolds the quiet ones: Mummy for a family, the group admin or warden for friends."""
    persona = body.persona.strip()[:30]
    if not persona:
        raise HTTPException(400, "Tell us who does the scolding")
    with Session() as s:
        group = _group(s, slug)
        _member_or_403(group, user)
        group.persona = persona
        s.commit()
        return {"persona": persona}


@app.post("/api/groups/{slug}/away")
def set_away(slug: str, body: Away, user: dict = Depends(require_user)):
    """Pause reminders for a few days. No reason asked. days=0 means "I'm back"."""
    with Session() as s:
        group = _group(s, slug)
        me = _member_or_403(group, user)
        me.away_until = dt.date.today() + dt.timedelta(days=max(0, min(body.days, 30))) if body.days else None
        s.commit()
        return {"away_until": me.away_until.isoformat() if me.away_until else None}


# ---------- notes ----------

@app.post("/api/groups/{slug}/notes")
async def upload_note(slug: str, file: UploadFile = File(...), day: dt.date | None = Form(None),
                      for_member: int | None = Form(None), user: dict = Depends(require_user)):
    """A recorded voice note from the signed-in member: transcribe with Saaras, extract facts."""
    data = await file.read()
    if not data or len(data) > MAX_NOTE_BYTES:
        raise HTTPException(400, "Voice notes must be under 25 seconds")
    day = day or dt.date.today()
    with Session() as s:
        group = _group(s, slug)
        member = _author(group, user, for_member)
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
def typed_note(slug: str, body: TypedNote, user: dict = Depends(require_user)):
    """A typed note, for anyone who can't record right now."""
    if not body.text.strip():
        raise HTTPException(400, "The note is empty")
    with Session() as s:
        group = _group(s, slug)
        member = _author(group, user, body.for_member)
        return _save_note(s, member, body.day or dt.date.today(), body.text.strip()[:600], None, None)


# ---------- episodes ----------

@app.post("/api/groups/{slug}/episodes")
def make_episode(slug: str, body: EpisodeRequest, user: dict = Depends(require_user)):
    """Today's episode from today's notes. Audio only when asked, because voices cost credits."""
    day = body.day or dt.date.today()
    with Session() as s:
        group = _group(s, slug)
        _member_or_403(group, user)
        members = {m.id: m for m in group.members}
        rows = s.scalars(select(Fact).where(Fact.member_id.in_(members), Fact.day == day)
                         .order_by(Fact.note_id, Fact.id)).all()
        rows = [f for f in rows if not f.sensitive or f.approved]
        if not rows:
            raise HTTPException(400, "No usable notes for this day yet" if s.scalar(
                select(VoiceNote.id).where(VoiceNote.member_id.in_(members), VoiceNote.day == day))
                else "No voice notes for this day yet")
        for kind in ("episode", "voice") if body.audio else ("episode",):
            if msg := over_cap(s, kind, slug):
                raise HTTPException(429, msg)
        today = [{"id": f"F{i}", "member": members[f.member_id].name, "text": f.text,
                  "quote": f.quote, "mood": f.mood, "topic": f.topic}
                 for i, f in enumerate(rows, 1)]
        names = {m.name: m.spoken_name for m in members.values()}
        fmap = {f"F{i}": f for i, f in enumerate(rows, 1)}
        silence = _silence_info(s, group, day)
        quiet, welcomes = quiet_members(silence, day), returning(silence, day)
        attach_past(s, quiet, silence, day)
        try:
            recalls, hmap = history.prepare(s, group, day, today, fmap)
            lines, report = make_script(today, recalls, quiet, day.isoformat(), names, set(names),
                                        group.persona, welcomes)
        except sarvam.SarvamError as e:
            s.rollback()
            raise HTTPException(502, f"Writing the episode failed: {e}")
        report["history"] = recalls
        report["aired_threads"] = history.record_aired(s, day, lines, hmap)
        report["quiet"], report["welcomes"] = quiet, welcomes
        ids = {m["name"]: m["id"] for m in silence}
        for q in quiet:  # remember what aired, so the howler fires once per silence
            s.add(Reminder(member_id=ids[q["member"]], level=q["level"], day=day))
        episode = Episode(group_id=group.id, day=day, script=lines, report=report)
        count_use(s, "episode", slug)
        if body.audio:
            try:
                wav, starts = render_audio_timed(lines, {m.name: m.gender for m in members.values()})
            except sarvam.SarvamError as e:
                raise HTTPException(502, f"Voicing the episode failed: {e}")
            episode.audio_path = save_audio(s, to_mp3(wav), "audio/mpeg")
            episode.report = {**report, "starts": starts}
            count_use(s, "voice", slug)
        s.add(episode)
        s.commit()
        return {"id": episode.id, "script": lines, "has_audio": bool(episode.audio_path)}


def _episode_for(session, episode_id: int, user: dict | None, write: bool = False) -> tuple[Episode, Group]:
    episode = session.get(Episode, episode_id)
    if not episode:
        raise HTTPException(404, "No such episode")
    group = session.get(Group, episode.group_id)
    if write:
        if not user:
            raise HTTPException(401, "Please sign in")
        _member_or_403(group, user)
    elif not _can_read(group, user):
        raise HTTPException(401 if not user else 403, "This episode is private to its station")
    return episode, group


@app.post("/api/episodes/{episode_id}/audio")
def voice_episode(episode_id: int, request: Request):
    """Voice an episode whose script already exists, so the script is never paid for twice."""
    with Session() as s:
        episode, group = _episode_for(s, episode_id, current_user(request), write=True)
        if episode.audio_path:
            return {"id": episode.id, "has_audio": True}
        if msg := over_cap(s, "voice", group.slug):
            raise HTTPException(429, msg)
        try:
            wav, starts = render_audio_timed(episode.script, {m.name: m.gender for m in group.members})
        except sarvam.SarvamError as e:
            raise HTTPException(502, f"Voicing the episode failed: {e}")
        episode.audio_path = save_audio(s, to_mp3(wav), "audio/mpeg")
        episode.report = {**(episode.report or {}), "starts": starts}  # a new dict, so the change is saved
        count_use(s, "voice", group.slug)
        s.commit()
        return {"id": episode.id, "has_audio": True}


@app.get("/api/languages")
def languages():
    return [{"code": c, "name": n, "native": native} for c, (n, native) in LANGUAGES.items()]


@app.get("/api/episodes/{episode_id}/translate")
def translate_episode(episode_id: int, lang: str, request: Request):
    """The script in a listener's language. Each translation is stored, so it's paid for once."""
    if lang not in LANGUAGES:
        raise HTTPException(400, "Unsupported language")
    with Session() as s:
        episode, group = _episode_for(s, episode_id, current_user(request))
        saved = (episode.report or {}).get("translations", {})
        if lang == "hi-IN":
            return {"lang": lang, "lines": [l["text"] for l in episode.script]}
        if lang not in saved:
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
def episode_audio(episode_id: int, request: Request, token: str | None = None):
    """Audio for the player. <audio> tags can't send headers, so the token may come as ?token=."""
    user = current_user(request)
    if not user and token:
        from .auth import _lookup
        user = _lookup(token)
    with Session() as s:
        episode, _ = _episode_for(s, episode_id, user)
        if not episode.audio_path:
            raise HTTPException(404, "This episode has no audio")
        data, mime = load_audio(s, episode.audio_path)
    headers = {"Cache-Control": "private, max-age=3600", "Accept-Ranges": "bytes"}
    # Browsers only let listeners skip around (and the script follow along) when the audio
    # can be fetched in byte ranges.
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("range", "").strip())
    if match and (match[1] or match[2]):
        size = len(data)
        start, end = (int(match[1]), int(match[2] or size - 1)) if match[1] else (size - int(match[2]), size - 1)
        start, end = max(start, 0), min(end, size - 1)
        if start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return Response(data[start:end + 1], status_code=206, media_type=mime, headers=headers)
    return Response(data, media_type=mime, headers=headers)


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
