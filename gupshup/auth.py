"""Who is calling: Supabase email-code login, checked on the server.

The browser signs in with Supabase and sends its access token with every request. The
server asks Supabase who the token belongs to (cached for a few minutes), so no JWT secret
is needed here and a revoked session stops working within minutes."""

import time

import requests
from fastapi import HTTPException, Request

from . import sarvam

SUPABASE_URL = sarvam.env("SUPABASE_URL")
SUPABASE_KEY = sarvam.env("SUPABASE_ANON_KEY")  # the public (publishable) key; safe in web pages
CACHE_SECONDS = 300
_cache: dict[str, tuple[float, dict]] = {}


def _lookup(token: str) -> dict | None:
    hit = _cache.get(token)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        r = requests.get(f"{SUPABASE_URL}/auth/v1/user", timeout=10,
                         headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {token}"})
    except requests.RequestException:
        raise HTTPException(503, "Couldn't reach the login service. Try again in a moment.")
    if r.status_code != 200:
        return None
    data = r.json()
    user = {"id": data["id"], "email": data.get("email") or "", "guest": bool(data.get("is_anonymous"))}
    if len(_cache) > 2000:
        _cache.clear()
    _cache[token] = (time.time() + CACHE_SECONDS, user)
    return user


def current_user(request: Request) -> dict | None:
    """The signed-in user, or None if the request has no valid session."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer ") or not SUPABASE_URL:
        return None
    return _lookup(header[7:].strip())


def require_user(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Please sign in")
    return user
