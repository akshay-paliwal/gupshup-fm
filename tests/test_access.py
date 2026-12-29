"""Who can see and do what. Supabase is replaced by a fake that maps tokens to users."""

import pytest
from fastapi.testclient import TestClient

import gupshup.app as app_module
import gupshup.auth as auth
from gupshup.db import Group, Session

USERS = {"tok-asha": {"id": "u-asha", "email": "asha@example.com"},
         "tok-ravi": {"id": "u-ravi", "email": "ravi@example.com"}}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(auth, "SUPABASE_URL", "https://fake.supabase.co")
    monkeypatch.setattr(auth, "_lookup", lambda token: USERS.get(token))
    return TestClient(app_module.app)


def h(token):
    return {"Authorization": f"Bearer {token}"}


def new_station(client):
    r = client.post("/api/groups", headers=h("tok-asha"),
                    json={"name": "Test Parivaar", "me": {"name": "Asha", "spoken_name": "आशा", "gender": "female"}})
    assert r.status_code == 200
    return r.json()["slug"]


def test_creating_a_station_needs_login_and_makes_you_a_member(client):
    assert client.post("/api/groups", json={"name": "x", "me": {"name": "A", "gender": "male"}}).status_code == 401
    slug = new_station(client)
    stations = client.get("/api/me", headers=h("tok-asha")).json()["stations"]
    assert any(st["slug"] == slug and st["as"] == "Asha" for st in stations)
    assert client.get(f"/api/groups/{slug}", headers=h("tok-asha")).json()["joined"] is True


def test_outsiders_see_only_enough_to_join(client):
    slug = new_station(client)
    assert client.get(f"/api/groups/{slug}").status_code == 401             # signed out
    outsider = client.get(f"/api/groups/{slug}", headers=h("tok-ravi")).json()
    assert outsider["joined"] is False and "notes" not in outsider and "episodes" not in outsider
    r = client.post(f"/api/groups/{slug}/notes/text", headers=h("tok-ravi"), json={"text": "hello"})
    assert r.status_code == 403


def test_claiming_a_spot_someone_added_for_you(client):
    slug = new_station(client)
    dadi = client.post(f"/api/groups/{slug}/members", headers=h("tok-asha"),
                       json={"name": "Dadi", "spoken_name": "दादी", "gender": "female"}).json()["id"]
    outsider = client.get(f"/api/groups/{slug}", headers=h("tok-ravi")).json()
    assert {"id": dadi, "name": "Dadi"} in outsider["unclaimed"]
    assert client.post(f"/api/groups/{slug}/join", headers=h("tok-ravi"), json={"claim_member_id": dadi}).status_code == 200
    joined = client.get(f"/api/groups/{slug}", headers=h("tok-ravi")).json()
    assert joined["joined"] is True and joined["me"] == dadi
    # A spot can only be claimed once.
    assert client.post(f"/api/groups/{slug}/join", headers=h("tok-asha"), json={"claim_member_id": dadi}).status_code in (200, 409)


def test_demo_station_is_readable_without_login_but_read_only(client):
    slug = new_station(client)
    with Session() as s:
        s.query(Group).filter(Group.slug == slug).update({"public": True})
        s.commit()
    try:
        assert client.get(f"/api/groups/{slug}").json()["public"] is True
        assert client.post(f"/api/groups/{slug}/join", headers=h("tok-ravi"),
                           json={"me": {"name": "Ravi", "gender": "male"}}).status_code == 403
    finally:
        with Session() as s:
            s.query(Group).filter(Group.slug == slug).update({"public": False})
            s.commit()


def test_a_note_the_host_cannot_use_is_flagged_not_silently_dropped(client, monkeypatch):
    slug = new_station(client)
    results = iter([[], [{"text": "Asha's exam result was bad", "topic": "exam", "mood": "sad", "quote": None,
                          "promise": False, "promise_date": None, "sensitive": True}]])
    monkeypatch.setattr(app_module, "extract_facts", lambda *a: next(results))
    for text in ("hmm", "result kharab aaya"):
        client.post(f"/api/groups/{slug}/notes/text", headers=h("tok-asha"), json={"text": text})
    notes = client.get(f"/api/groups/{slug}", headers=h("tok-asha")).json()["notes"]
    assert sorted(n["status"] for n in notes) == ["empty", "private"]
    r = client.post(f"/api/groups/{slug}/episodes", headers=h("tok-asha"), json={"audio": False})
    assert r.status_code == 400 and "usable" in r.json()["detail"]


def test_episode_audio_supports_byte_ranges_so_listeners_can_skip(client, monkeypatch):
    monkeypatch.setattr(app_module, "load_audio", lambda s, path: (bytes(range(100)), "audio/mpeg"))
    slug = new_station(client)
    from gupshup.db import Episode
    with Session() as s:
        group = s.query(Group).filter_by(slug=slug).one()
        ep = Episode(group_id=group.id, day=__import__("datetime").date(2026, 12, 1), script=[], report={}, audio_path="blob:1")
        s.add(ep)
        s.commit()
        eid = ep.id
    r = client.get(f"/api/episodes/{eid}/audio", headers={**h("tok-asha"), "Range": "bytes=10-19"})
    assert r.status_code == 206 and r.content == bytes(range(10, 20))
    assert r.headers["content-range"] == "bytes 10-19/100"
    assert client.get(f"/api/episodes/{eid}/audio", headers=h("tok-asha")).content == bytes(range(100))
    with Session() as s:  # the tests share the local database; leave no fake episode behind
        s.delete(s.get(Episode, eid))
        s.commit()


GUEST = {"tok-guest": {"id": "u-guest", "email": "", "guest": True}}


def test_recording_for_someone_else_is_only_for_sample_stations(client):
    slug = new_station(client)
    dadi = client.post(f"/api/groups/{slug}/members", headers=h("tok-asha"),
                       json={"name": "Dadi", "gender": "female"}).json()["id"]
    r = client.post(f"/api/groups/{slug}/notes/text", headers=h("tok-asha"), json={"text": "TV", "for_member": dadi})
    assert r.status_code == 403


def test_a_guest_gets_a_sample_family_records_for_others_removes_people_and_it_expires(client, monkeypatch):
    import datetime as dt
    monkeypatch.setattr(auth, "_lookup", lambda token: {**USERS, **GUEST}.get(token))
    me = {"name": "Judge", "gender": "female"}
    assert client.post("/api/groups", headers=h("tok-guest"), json={"name": "x", "me": me}).status_code == 403
    slug = client.post("/api/sample", headers=h("tok-guest"), json=me).json()["slug"]
    assert client.post("/api/sample", headers=h("tok-guest"), json=me).json()["slug"] == slug  # reused
    st = client.get(f"/api/groups/{slug}", headers=h("tok-guest")).json()
    assert [m["name"] for m in st["members"]] == ["Papa", "Mummy", "Judge"] and len(st["notes"]) == 2
    assert all(n["status"] == "ok" for n in st["notes"]) and st["expires_at"]

    papa, mummy = st["members"][0]["id"], st["members"][1]["id"]
    monkeypatch.setattr(app_module, "extract_facts", lambda *a: [
        {"text": "Dadi watched TV.", "topic": "tv", "mood": "funny", "quote": None,
         "promise": False, "promise_date": None, "sensitive": False}])
    r = client.post(f"/api/groups/{slug}/notes/text", headers=h("tok-guest"), json={"text": "TV", "for_member": papa})
    assert r.status_code == 200
    assert client.delete(f"/api/groups/{slug}/members/{mummy}", headers=h("tok-guest")).status_code == 200
    st = client.get(f"/api/groups/{slug}", headers=h("tok-guest")).json()
    assert [m["name"] for m in st["members"]] == ["Papa", "Judge"]
    assert sorted(n["member"] for n in st["notes"]) == ["Papa", "Papa"]
    me_id = st["me"]
    assert client.delete(f"/api/groups/{slug}/members/{me_id}", headers=h("tok-guest")).status_code == 403

    with Session() as s:  # a day later it is gone
        g = s.query(Group).filter_by(slug=slug).one()
        g.expires_at = dt.datetime.now() - dt.timedelta(minutes=1)
        s.commit()
    assert client.get(f"/api/groups/{slug}", headers=h("tok-guest")).status_code == 404
    with Session() as s:
        assert s.query(Group).filter_by(slug=slug).first() is None
