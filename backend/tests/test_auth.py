import sqlite3

import pytest

from app.auth import create_user, hash_token, reset_token, user_for_token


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
