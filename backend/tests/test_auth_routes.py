from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user
from app.auth_routes import BAD_INVITE, BAD_PASSKEY, COOKIE_MAX_AGE
from app.deps import SESSION_COOKIE
from app.invites import create_invite
from app.main import app
from app.sessions import create_session
from tests.fake_phone import FakePhone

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


@pytest.fixture
def browser(test_db):
    """A browser on the real site: HTTPS, so it sends the Secure cookie back."""
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def invite(conn):
    create_user(conn, "anna")
    return create_invite(conn, "anna", datetime.now(UTC))


def accept(browser, invite, phone):
    """Open the invite link and make a passkey, like the web app will."""
    step1 = browser.post("/auth/register/options", json={"invite": invite}).json()
    return browser.post(
        "/auth/register",
        json={
            "invite": invite,
            "challenge_id": step1["challenge_id"],
            "credential": phone.create(step1["options"]),
        },
    )


def sign_in_with(browser, phone):
    step1 = browser.post("/auth/sign-in/options").json()
    return browser.post(
        "/auth/sign-in",
        json={
            "challenge_id": step1["challenge_id"],
            "credential": phone.sign(step1["options"]),
        },
    )


def test_an_invite_adds_a_passkey_and_signs_in(browser, invite):
    response = accept(browser, invite, FakePhone())

    assert response.status_code == 200
    assert response.json() == {"user": "anna"}
    assert browser.get("/auth/me").json() == {"user": "anna"}


def test_the_session_cookie_is_locked_down(browser, invite):
    cookie = accept(browser, invite, FakePhone()).headers["set-cookie"]

    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=strict" in cookie
    assert f"Max-Age={COOKIE_MAX_AGE}" in cookie


def test_an_invite_works_once(browser, invite):
    accept(browser, invite, FakePhone())

    response = browser.post("/auth/register/options", json={"invite": invite})

    assert response.status_code == 400
    assert response.json() == {"detail": BAD_INVITE}


def test_unknown_invite_is_refused(browser):
    response = browser.post("/auth/register/options", json={"invite": "nope"})

    assert response.status_code == 400


def test_a_failed_passkey_keeps_the_invite(browser, invite):
    look_alike = FakePhone(origin="https://bus-alarm.example.com")

    failed = accept(browser, invite, look_alike)

    assert failed.status_code == 400
    assert failed.json() == {"detail": BAD_PASSKEY}
    assert accept(browser, invite, FakePhone()).status_code == 200


def test_the_passkey_signs_in_on_another_browser(browser, invite):
    phone = FakePhone()
    accept(browser, invite, phone)
    other = TestClient(app, base_url="https://testserver")

    response = sign_in_with(other, phone)

    assert response.json() == {"user": "anna"}
    assert other.get("/auth/me").json() == {"user": "anna"}


def test_unknown_passkey_doesnt_sign_in(browser):
    response = sign_in_with(browser, FakePhone())

    assert response.status_code == 400
    assert response.json() == {"detail": BAD_PASSKEY}
    assert "set-cookie" not in response.headers
    assert browser.get("/auth/me").status_code == 401
