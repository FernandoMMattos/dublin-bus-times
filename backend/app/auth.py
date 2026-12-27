import hashlib
import secrets
import sqlite3
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE
)"""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def stamp(moment: datetime) -> str:
    """A time as text that sorts in time order: always UTC, whole seconds.
    SQLite has no date type, so expiry times are stored as this text and compared with < and >."""

    return moment.astimezone(UTC).isoformat(timespec="seconds")


def create_user(conn: sqlite3.Connection, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute(
            "INSERT INTO users (id, token_hash) VALUES (?, ?)",
            (user_id, hash_token(token)),
        )
        return token


def user_for_token(conn: sqlite3.Connection, token: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM users WHERE token_hash = ?", (hash_token(token),)
    ).fetchone()
    return row[0] if row else None


def reset_token(conn: sqlite3.Connection, user_id: str) -> str | None:
    token = secrets.token_urlsafe(32)
    with conn:
        cursor = conn.execute(
            "UPDATE users SET token_hash = ? WHERE id = ?",
            (hash_token(token), user_id),
        )
    return token if cursor.rowcount == 1 else None


def user_exists(conn: sqlite3.Connection, user_id: str) -> bool:
    row = conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone()
    return row is not None


# Every table that keeps something for a user, in its user_id column.
USER_TABLES = (
    "sessions",
    "passkeys",
    "invites",
    "ntfy_topics",
    "names",
    "profiles",
    "schedule",
    "email_days",
    "email_keys",
    "watches",
    "checkins",
)


def delete_user(conn: sqlite3.Connection, user_id: str) -> None:
    """Delete a user and everything saved for them: all of it, or, if something fails, none of it"""
    with conn:
        for table in USER_TABLES:
            # A ? can only stand for a value, not a table name. The names
            # come from the list above, never from a request, so this is safe.
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
