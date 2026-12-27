import sqlite3
from datetime import UTC, date, datetime, time

import pytest

from app.auth import (
    USER_TABLES,
    create_user,
    delete_user,
    hash_token,
    reset_token,
    user_exists,
    user_for_token,
)
from app.checkins import check_in
from app.inbound import new_email_key
from app.invites import create_invite
from app.names import save_name
from app.notify import new_topic
from app.profiles import Shift
from app.schedule import DayPlan, save_days, save_email_days
from app.sessions import create_session
from app.watch import Watch, save_watch


def test_token_finds_its_user(conn):
    token = create_user(conn, "me")

    assert user_for_token(conn, token) == "me"


def test_unknown_token_finds_nobody(conn):
    create_user(conn, "me")

    assert user_for_token(conn, "not-a-real-token") is None


def test_each_user_gets_a_different_token(conn):
    assert create_user(conn, "me") != create_user(conn, "friend")


def test_only_the_hash_is_stored(conn):
    token = create_user(conn, "me")

    (stored,) = conn.execute("SELECT token_hash FROM users").fetchone()
    assert stored != token
    assert stored == hash_token(token)


def test_user_ids_are_unique(conn):
    create_user(conn, "me")

    with pytest.raises(sqlite3.IntegrityError):
        create_user(conn, "me")


def test_reset_gives_a_working_token(conn):
    create_user(conn, "me")

    new_token = reset_token(conn, "me")

    assert new_token is not None
    assert user_for_token(conn, new_token) == "me"


def test_reset_disables_the_old_token(conn):
    old_token = create_user(conn, "me")

    reset_token(conn, "me")

    assert user_for_token(conn, old_token) is None


def test_reset_leaves_other_users_alone(conn):
    create_user(conn, "me")
    friend_token = create_user(conn, "friend")

    reset_token(conn, "me")

    assert user_for_token(conn, friend_token) == "friend"


def test_reset_for_unknown_user_returns_none(conn):
    assert reset_token(conn, "nobody") is None
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone() == (0,)


MONDAY = date(2026, 12, 14)


def save_everything(conn, user_id):
    """Save something for this user in every table that has a user_id."""
    now = datetime.now(UTC)
    create_user(conn, user_id)
    create_session(conn, user_id, now)
    create_invite(conn, user_id, now)
    save_days(conn, user_id, {MONDAY: DayPlan.MORNING})
    save_email_days(conn, user_id, {MONDAY: time(7)})
    new_email_key(conn, user_id)
    save_watch(conn, Watch(user_id, MONDAY, Shift.MORNING, now))
    check_in(conn, user_id, MONDAY)
    new_topic(conn, user_id)
    save_name(conn, user_id, user_id.title())
    with conn:
        conn.execute(
            "INSERT INTO passkeys (id, user_id, public_key, sign_count) "
            "VALUES (?, ?, ?, 0)",
            (f"{user_id}-passkey", user_id, b"public key"),
        )
        conn.execute(
            "INSERT INTO profiles (user_id, profile) VALUES (?, '{}')", (user_id,)
        )


def rows_for(conn, user_id):
    """How many rows each table keeps for this user."""
    return {
        table: conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        for table in USER_TABLES
    }


def test_delete_user_removes_everything_saved_for_them(conn):
    save_everything(conn, "me")
    save_everything(conn, "friend")

    delete_user(conn, "me")

    assert not user_exists(conn, "me")
    assert set(rows_for(conn, "me").values()) == {0}
    # Nobody else loses anything.
    assert user_exists(conn, "friend")
    assert set(rows_for(conn, "friend").values()) == {1}


def test_delete_user_knows_every_table_with_users(conn):
    """A new table with a user_id column has to go in USER_TABLES too,
    or deleting an account would leave its rows behind."""
    rows = conn.execute(
        "SELECT m.name FROM sqlite_master AS m, pragma_table_info(m.name) AS c "
        "WHERE m.type = 'table' AND c.name = 'user_id'"
    ).fetchall()

    assert {name for (name,) in rows} == set(USER_TABLES)
