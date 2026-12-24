import re
import secrets
import sqlite3
from datetime import datetime

from app.auth import hash_token, stamp

SCHEMA = """
CREATE TABLE IF NOT EXISTS email_keys (
    user_id TEXT PRIMARY KEY,
    key_hash TEXT NOT NULL UNIQUE,
    gmail_code TEXT, -- from Gmail's forwarding confirmation, to show on the Account tab
    last_email_at TEXT,
    days_changed INTEGER -- by the last email, or NULL if it couldn't be read
)"""

KEY_IN_ADDRESS = re.compile(r"\+([0-9a-f]+)@")
GMAIL_CODE = re.compile(r"\(#(\d+)\)")


def new_email_key(conn: sqlite3.Connection, user_id: str) -> str:
    """A new key for my schedule email address. The old address stops working"""
    key = secrets.token_hex(16)
    with conn:
        conn.execute(
            """INSERT INTO email_keys (user_id, key_hash) VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET key_hash = excluded.key_hash,
            gmail_code = NULL, last_email_at = NULL, days_changed = NULL""",
            (user_id, hash_token(key)),
        )
    return key


def user_for_address(conn: sqlite3.Connection, address: str) -> str | None:
    """Whose address an email was sent to, from the key in it"""
    found = KEY_IN_ADDRESS.search(address.lower())
    if found is None:
        return None
    row = conn.execute(
        "SELECT user_id FROM email_keys WHERE key_hash = ?",
        (hash_token(found[1]),),
    ).fetchone()
    return row[0] if row else None


def gmail_code_in(subject: str) -> str | None:
    found = GMAIL_CODE.search(subject)
    return found[1] if found else None


def save_gmail_code(conn: sqlite3.Connection, user_id: str, code: str) -> None:
    with conn:
        conn.execute(
            "UPDATE email_keys SET gmail_code = ? WHERE user_id = ?", (code, user_id)
        )


def save_result(
    conn: sqlite3.Connection, user_id: str, at: datetime, days_changed: int | None
) -> None:
    """Remember when the last schedule email came and what it changed."""
    with conn:
        conn.execute(
            """UPDATE email_keys SET last_email_at = ?, days_changed = ? WHERE user_id = ?""",
            (stamp(at), days_changed, user_id),
        )
