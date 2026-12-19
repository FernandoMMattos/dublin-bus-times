import secrets
import sqlite3
from datetime import UTC, datetime, timedelta

from app.auth import hash_token

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at TEXT NOT NULL)"""

# A session ends after this long without being used. Each use starts the
# count again, so someone who opens the app at least every few months
# never has to sign in again.
SESSION_LENGTH = timedelta(days=90)


def _expiry(now: datetime) -> str:
    # Always UTC and whole seconds, so the text sorts in time order and
    # SQLite can compare it with < and >.
    return (now + SESSION_LENGTH).astimezone(UTC).isoformat(timespec="seconds")


def _stamp(now: datetime) -> str:
    return now.astimezone(UTC).isoformat(timespec="seconds")


def create_session(conn: sqlite3.Connection, user_id: str, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_stamp(now),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (hash_token(token), user_id, _expiry(now)),
        )
    return token


def user_for_session(conn: sqlite3.Connection, token: str, now: datetime) -> str | None:
    with conn:
        row = conn.execute(
            "UPDATE sessions SET expires_at = ? "
            "WHERE token_hash = ? AND expires_at > ? RETURNING user_id",
            (_expiry(now), hash_token(token), _stamp(now)),
        ).fetchone()
    return row[0] if row else None


def end_session(conn: sqlite3.Connection, token: str) -> None:
    with conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
