from datetime import UTC, datetime, timedelta

from app.auth import hash_token
from app.invites import INVITE_LENGTH, create_invite, invited_user, use_invite

NOW = datetime(2026, 12, 19, 21, 0, tzinfo=UTC)


def test_invite_finds_its_user(conn):
    token = create_invite(conn, "anna", NOW)

    assert invited_user(conn, token, NOW) == "anna"


def test_looking_doesnt_use_it_up(conn):
    token = create_invite(conn, "anna", NOW)

    invited_user(conn, token, NOW)

    assert invited_user(conn, token, NOW) == "anna"


def test_unknown_invite_finds_nobody(conn):
    create_invite(conn, "anna", NOW)

    assert invited_user(conn, "not-a-real-invite", NOW) is None


def test_invite_works_until_it_runs_out(conn):
    token = create_invite(conn, "anna", NOW)

    assert invited_user(conn, token, NOW + INVITE_LENGTH - timedelta(minutes=1))
    assert invited_user(conn, token, NOW + INVITE_LENGTH) is None


def test_used_invite_finds_nobody(conn):
    token = create_invite(conn, "anna", NOW)

    use_invite(conn, token)

    assert invited_user(conn, token, NOW) is None


def test_only_the_hash_is_stored(conn):
    token = create_invite(conn, "anna", NOW)

    (stored,) = conn.execute("SELECT token_hash FROM invites").fetchone()
    assert stored == hash_token(token)


def test_making_an_invite_clears_ones_that_ran_out(conn):
    create_invite(conn, "old", NOW)

    create_invite(conn, "anna", NOW + INVITE_LENGTH)

    assert conn.execute("SELECT user_id FROM invites").fetchall() == [("anna",)]
