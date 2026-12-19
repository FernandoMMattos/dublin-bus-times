from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user
from app.deps import SESSION_COOKIE
from app.main import app
from app.sessions import create_session

WEEK = {"start": "2026-12-14", "end": "2026-12-20"}


@pytest.fixture
def signed_in(test_db, conn):
    """A browser signed in as "me": it has a session cookie, no key."""
    create_user(conn, "me")
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE, create_session(conn, "me", datetime.now(UTC)))
    return client


def test_me_with_a_session(signed_in):
    response = signed_in.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == {"user": "me"}


def test_me_with_a_key(client):
    assert client.get("/auth/me").json() == {"user": "me"}


def test_me_needs_signing_in(anon_client):
    assert anon_client.get("/auth/me").status_code == 401


def test_a_session_works_for_the_other_routes(signed_in):
    assert signed_in.get("/schedule", params=WEEK).status_code == 200


def test_unknown_session_is_rejected(anon_client):
    anon_client.cookies.set(SESSION_COOKIE, "not-a-real-session")

    assert anon_client.get("/auth/me").status_code == 401


def test_a_key_still_works_next_to_an_old_session(client):
    client.cookies.set(SESSION_COOKIE, "not-a-real-session")

    assert client.get("/auth/me").status_code == 200


def test_sign_out_ends_the_session(signed_in):
    token = signed_in.cookies[SESSION_COOKIE]

    response = signed_in.post("/auth/sign-out")

    assert response.status_code == 204
    # The browser is told to forget the cookie...
    assert response.headers["set-cookie"].startswith(f'{SESSION_COOKIE}="";')
    assert "Max-Age=0" in response.headers["set-cookie"]
    # ...and the server forgets the session, so a copy of it is useless.
    copy = TestClient(app, cookies={SESSION_COOKIE: token})
    assert copy.get("/auth/me").status_code == 401


def test_sign_out_without_a_session(anon_client):
    assert anon_client.post("/auth/sign-out").status_code == 204
