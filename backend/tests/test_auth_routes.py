from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import deps
from app.auth import create_user, user_exists, user_for_token
from app.auth_routes import BAD_INVITE, BAD_PASSKEY, COOKIE_MAX_AGE
from app.deps import SESSION_COOKIE
from app.invites import create_invite, invited_user
from app.main import app
from app.passkeys import APP_ORIGIN
from tests.fake_phone import FakePhone


def test_me_with_a_session(client):
    response = client.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == {"user": "me", "name": None, "owner": False}


def test_me_needs_signing_in(anon_client):
    assert anon_client.get("/auth/me").status_code == 401


def test_unknown_session_is_rejected(anon_client):
    anon_client.cookies.set(SESSION_COOKIE, "not-a-real-session")

    assert anon_client.get("/auth/me").status_code == 401


def test_sign_out_ends_the_session(client):
    token = client.cookies[SESSION_COOKIE]

    response = client.post("/auth/sign-out")

    assert response.status_code == 204
    # The browser is told to forget the cookie...
    assert response.headers["set-cookie"].startswith(f'{SESSION_COOKIE}="";')
    assert "Max-Age=0" in response.headers["set-cookie"]
    # ...and the server forgets the session, so a copy of it is useless.
    copy = TestClient(app, cookies={SESSION_COOKIE: token})
    assert copy.get("/auth/me").status_code == 401


def test_sign_out_without_a_session(anon_client):
    assert anon_client.post("/auth/sign-out").status_code == 204


def test_a_new_shortcut_key(client, conn, key):
    response = client.post("/auth/shortcut-key")

    assert response.status_code == 200
    assert user_for_token(conn, response.json()["key"]) == "me"
    # The old key stops working, so a key on a lost phone can be turned off.
    assert user_for_token(conn, key) is None


def test_a_new_key_needs_signing_in(anon_client):
    assert anon_client.post("/auth/shortcut-key").status_code == 401


def test_no_key_for_an_account_deleted_meanwhile(client, monkeypatch):
    # The account can go between checking the session and saving the key.
    monkeypatch.setattr("app.auth_routes.reset_token", lambda conn, user: None)

    assert client.post("/auth/shortcut-key").status_code == 401


def test_delete_my_account(client, shortcut, conn):
    client.put("/schedule", json={"days": {"2026-12-14": "morning"}})
    session = client.cookies[SESSION_COOKIE]

    response = client.delete("/auth/me")

    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert not user_exists(conn, "me")
    assert conn.execute("SELECT COUNT(*) FROM schedule").fetchone() == (0,)
    # Copies of the session and the Shortcut key stop working too.
    copy = TestClient(app, cookies={SESSION_COOKIE: session})
    assert copy.get("/auth/me").status_code == 401
    assert shortcut.get("/plan", params={"slot": "morning"}).status_code == 401


def test_change_my_name(client):
    response = client.put("/auth/me/name", json={"name": "Anna"})

    assert response.status_code == 200
    assert response.json() == {"user": "me", "name": "Anna", "owner": False}
    assert client.get("/auth/me").json() == {
        "user": "me",
        "name": "Anna",
        "owner": False,
    }


def test_a_new_name_replaces_the_old_one(client):
    client.put("/auth/me/name", json={"name": "Anna"})

    client.put("/auth/me/name", json={"name": "Anna Byrne"})

    assert client.get("/auth/me").json()["name"] == "Anna Byrne"


def test_spaces_around_a_name_are_dropped(client):
    response = client.put("/auth/me/name", json={"name": "  Anna Byrne  "})

    assert response.json()["name"] == "Anna Byrne"


@pytest.mark.parametrize("empty", ["", "   "])
def test_an_empty_name_forgets_it(client, empty):
    client.put("/auth/me/name", json={"name": "Anna"})

    response = client.put("/auth/me/name", json={"name": empty})

    assert response.json() == {"user": "me", "name": None, "owner": False}


@pytest.mark.parametrize(
    ("name", "status"), [("A" * 40, 200), ("A" * 41, 422), (" " + "A" * 40, 200)]
)
def test_a_name_has_at_most_40_letters(client, name, status):
    assert client.put("/auth/me/name", json={"name": name}).status_code == status


def test_my_name_is_mine_only(client, sign_in, conn):
    create_user(conn, "friend")
    client.put("/auth/me/name", json={"name": "Anna"})

    assert sign_in("friend").get("/auth/me").json() == {
        "user": "friend",
        "name": None,
        "owner": False,
    }


def test_the_name_comes_back_when_signing_in(browser, invite):
    phone = FakePhone()
    accept(browser, invite, phone)
    browser.put("/auth/me/name", json={"name": "Anna"})
    other = TestClient(app, base_url="https://testserver")

    assert sign_in_with(other, phone).json() == {
        "user": "anna",
        "name": "Anna",
        "owner": False,
    }


def test_changing_a_name_needs_signing_in(anon_client):
    assert anon_client.put("/auth/me/name", json={"name": "Anna"}).status_code == 401


def test_deleting_an_account_needs_signing_in(anon_client):
    assert anon_client.delete("/auth/me").status_code == 401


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
    assert response.json() == {"user": "anna", "name": None, "owner": False}
    assert browser.get("/auth/me").json() == {
        "user": "anna",
        "name": None,
        "owner": False,
    }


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


def test_session_says_who_is_signed_in(client):
    response = client.get("/auth/session")

    assert response.status_code == 200
    assert response.json() == {"user": "me", "name": None, "owner": False}


def test_session_is_null_when_signed_out(anon_client):
    response = anon_client.get("/auth/session")

    assert response.status_code == 200
    assert response.json() is None


def test_session_is_null_for_an_unknown_session(anon_client):
    anon_client.cookies.set(SESSION_COOKIE, "not-a-real-session")

    assert anon_client.get("/auth/session").json() is None


def test_the_shortcut_key_isnt_a_session(shortcut):
    assert shortcut.get("/auth/session").json() is None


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

    assert response.json() == {"user": "anna", "name": None, "owner": False}
    assert other.get("/auth/me").json() == {
        "user": "anna",
        "name": None,
        "owner": False,
    }


def test_unknown_passkey_doesnt_sign_in(browser):
    response = sign_in_with(browser, FakePhone())

    assert response.status_code == 400
    assert response.json() == {"detail": BAD_PASSKEY}
    assert "set-cookie" not in response.headers
    assert browser.get("/auth/me").status_code == 401


LINK = f"{APP_ORIGIN}/#invite="


@pytest.fixture
def owner(client, monkeypatch):
    """The web app, signed in as "me", who runs this server."""
    monkeypatch.setattr(deps, "OWNER_ID", "me")
    return client


def test_me_says_who_runs_the_server(owner, sign_in, conn):
    create_user(conn, "friend")

    assert owner.get("/auth/me").json()["owner"] is True
    assert sign_in("friend").get("/auth/me").json()["owner"] is False


def test_the_owner_invites_someone_new(owner, browser, conn, caplog):
    caplog.set_level("INFO")

    response = owner.post("/auth/invites", json={"user_id": "anna"})

    assert response.status_code == 200
    assert response.json()["user_id"] == "anna"
    assert user_exists(conn, "anna")
    link = response.json()["link"]
    assert link.startswith(LINK)
    token = link.removeprefix(LINK)
    assert accept(browser, token, FakePhone()).json()["user"] == "anna"
    assert "me invited anna for a new account" in caplog.text
    assert token not in caplog.text


def test_someone_with_an_account_isnt_invited_by_mistake(owner, conn):
    create_user(conn, "anna")

    response = owner.post("/auth/invites", json={"user_id": "anna"})

    assert response.status_code == 409
    assert response.json() == {"detail": "anna already has an account."}
    assert conn.execute("SELECT COUNT(*) FROM invites").fetchone() == (0,)


def test_a_new_phone_adds_a_passkey_to_their_account(owner, conn, caplog):
    caplog.set_level("INFO")
    create_user(conn, "anna")

    response = owner.post("/auth/invites", json={"user_id": "anna", "new_phone": True})

    token = response.json()["link"].removeprefix(LINK)
    assert invited_user(conn, token, datetime.now(UTC)) == "anna"
    assert "me invited anna for a new phone" in caplog.text


@pytest.mark.parametrize("user_id", ["", "Anna", "anna smith", "anna!", "a" * 31])
def test_a_user_id_is_short_and_plain(owner, conn, user_id):
    response = owner.post("/auth/invites", json={"user_id": user_id})

    assert response.status_code == 422
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone() == (1,)


@pytest.mark.parametrize("owner_id", ["boss", None])
def test_only_the_owner_can_invite(client, conn, monkeypatch, owner_id):
    monkeypatch.setattr(deps, "OWNER_ID", owner_id)

    response = client.post("/auth/invites", json={"user_id": "anna"})

    assert response.status_code == 403
    assert not user_exists(conn, "anna")


def test_inviting_needs_signing_in(anon_client):
    response = anon_client.post("/auth/invites", json={"user_id": "anna"})

    assert response.status_code == 401
