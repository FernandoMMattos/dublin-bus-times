import secrets
import sqlite3
from datetime import datetime, timedelta

from app.auth import hash_token, stamp
from app.passkeys import APP_ORIGIN

SCHEMA = """
CREATE TABLE IF NOT EXISTS invites (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at TEXT NOT NULL
)"""

INVITE_LENGTH = timedelta(days=7)


def create_invite(conn: sqlite3.Connection, user_id: str, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("DELETE FROM invites WHERE expires_at <= ?", (stamp(now),))
        conn.execute(
            "INSERT INTO invites (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (hash_token(token), user_id, stamp(now + INVITE_LENGTH)),
        )
    return token


def invited_user(conn: sqlite3.Connection, token: str, now: datetime) -> str | None:
    """Who the invite is for, if it's still valid. Looking doesn't use it up."""
    row = conn.execute(
        "SELECT user_id FROM invites WHERE token_hash = ? AND expires_at > ?",
        (hash_token(token), stamp(now)),
    ).fetchone()
    return row[0] if row else None


def use_invite(conn: sqlite3.Connection, token: str) -> None:
    with conn:
        conn.execute("DELETE FROM invites WHERE token_hash = ?", (hash_token(token),))


def invite_link(token: str) -> str:
    return f"{APP_ORIGIN}/#invite={token}"
