import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime

from app.auth import hash_token, stamp

# One row per person who has a schedule email address.
SCHEMA = """
CREATE TABLE IF NOT EXISTS email_keys (
    user_id TEXT PRIMARY KEY,
    key_hash TEXT NOT NULL UNIQUE,
    gmail_code TEXT, -- from Gmail's forwarding confirmation, to show on the Account tab
    last_email_at TEXT,
    days_changed INTEGER -- by the last email, or NULL if it couldn't be read
)"""

# The key goes after a + in the address: base+key@cloudmailin.net
KEY_IN_ADDRESS = re.compile(r"\+([0-9a-f]+)@")
# Gmail's confirmation subject starts like (#123456789) Gmail Forwarding Confirmation
CODE_IN_SUBJECT = re.compile(r"\(#(\d+)\)")
CODE_IN_BODY = re.compile(r"code\D{0,20}(\d{6,})", re.IGNORECASE)


def new_email_key(conn: sqlite3.Connection, user_id: str) -> str:
    """A new key for my schedule email address. The old address stops working."""
    # Hex, not token_urlsafe: mail servers may change an address to lower case,
    # and hex is lower case already.
    key = secrets.token_hex(16)
    with conn:
        conn.execute(
            """INSERT INTO email_keys (user_id, key_hash) VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET key_hash = excluded.key_hash,
            gmail_code = NULL, last_email_at = NULL, days_changed = NULL""",
            (user_id, hash_token(key)),
        )
    return key


def address_with(base: str, key: str) -> str:
    """The key goes after a +: base@domain becomes base+key@domain."""
    name, domain = base.rsplit("@", 1)
    return f"{name}+{key}@{domain}"


def user_for_address(conn: sqlite3.Connection, address: str) -> str | None:
    """Whose address an email was sent to, from the key in it."""
    found = KEY_IN_ADDRESS.search(address.lower())
    if found is None:
        return None
    row = conn.execute(
        "SELECT user_id FROM email_keys WHERE key_hash = ?",
        (hash_token(found[1]),),
    ).fetchone()
    return row[0] if row else None


def gmail_code_in(subject: str, body: str) -> str | None:
    found = CODE_IN_SUBJECT.search(subject) or CODE_IN_BODY.search(body)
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


@dataclass
class EmailStatus:
    gmail_code: str | None
    last_email_at: datetime | None
    days_changed: int | None


def email_status(conn: sqlite3.Connection, user_id: str) -> EmailStatus | None:
    """What has come to my address so far, or None if I haven't made one."""
    row = conn.execute(
        "SELECT gmail_code, last_email_at, days_changed FROM email_keys"
        " WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        return None
    gmail_code, last_email_at, days_changed = row
    return EmailStatus(
        gmail_code=gmail_code,
        last_email_at=datetime.fromisoformat(last_email_at) if last_email_at else None,
        days_changed=days_changed,
    )
