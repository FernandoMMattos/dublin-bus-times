from datetime import UTC, datetime, timedelta

from app.auth import hash_token
from app.sessions import (
    SESSION_LENGTH,
    create_session,
    end_session,
    user_for_session,
)

NOW = datetime(2026, 12, 19, 21, 0, tzinfo=UTC)


def test_session_finds_its_user(conn):
    token = create_session(conn, "me", NOW)

    assert user_for_session(conn, token, NOW) == "me"


def test_unknown_session_finds_nobody(conn):
    create_session(conn, "me", NOW)

    assert user_for_session(conn, "not-a-real-session", NOW) is None


def test_each_sign_in_gets_its_own_session(conn):
    phone = create_session(conn, "me", NOW)
    laptop = create_session(conn, "me", NOW)

    assert phone != laptop
    assert user_for_session(conn, phone, NOW) == "me"
    assert user_for_session(conn, laptop, NOW) == "me"


def test_only_the_hash_is_stored(conn):
    token = create_session(conn, "me", NOW)

    (stored,) = conn.execute("SELECT token_hash FROM sessions").fetchone()
    assert stored == hash_token(token)


def test_unused_session_runs_out(conn):
    token = create_session(conn, "me", NOW)

    assert user_for_session(conn, token, NOW + SESSION_LENGTH) is None


def test_using_a_session_extends_it(conn):
    token = create_session(conn, "me", NOW)
    later = NOW + SESSION_LENGTH - timedelta(days=1)

    user_for_session(conn, token, later)

    assert user_for_session(conn, token, NOW + SESSION_LENGTH) == "me"


def test_ended_session_finds_nobody(conn):
    token = create_session(conn, "me", NOW)

    end_session(conn, token)

    assert user_for_session(conn, token, NOW) is None


def test_ending_one_session_keeps_the_others(conn):
    phone = create_session(conn, "me", NOW)
    laptop = create_session(conn, "me", NOW)

    end_session(conn, phone)

    assert user_for_session(conn, laptop, NOW) == "me"


def test_signing_in_clears_sessions_that_ran_out(conn):
    create_session(conn, "old", NOW)

    create_session(conn, "me", NOW + SESSION_LENGTH)

    users = conn.execute("SELECT user_id FROM sessions").fetchall()
    assert users == [("me",)]
