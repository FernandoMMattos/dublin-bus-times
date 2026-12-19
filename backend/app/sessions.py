import secrets
import sqlite3
from datetime import datetime, timedelta

from app.auth import hash_token, stamp

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at TEXT NOT NULL)"""

# A session ends after this long without being used. Each use starts the
# count again, so someone who opens the app at least every few months
# never has to sign in again.
SESSION_LENGTH = timedelta(days=90)


def create_session(conn: sqlite3.Connection, user_id: str, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (stamp(now),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (hash_token(token), user_id, stamp(now + SESSION_LENGTH)),
        )
    return token


def user_for_session(conn: sqlite3.Connection, token: str, now: datetime) -> str | None:
    with conn:
        row = conn.execute(
            "UPDATE sessions SET expires_at = ? "
            "WHERE token_hash = ? AND expires_at > ? RETURNING user_id",
            (stamp(now + SESSION_LENGTH), hash_token(token), stamp(now)),
        ).fetchone()
    return row[0] if row else None


def end_session(conn: sqlite3.Connection, token: str) -> None:
    with conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))
