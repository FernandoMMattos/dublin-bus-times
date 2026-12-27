import secrets
import sqlite3
from urllib.parse import quote

import httpx

NTFY_URL = "https://ntfy.sh"

SCHEMA = """
CREATE TABLE IF NOT EXISTS ntfy_topics (
    user_id TEXT PRIMARY KEY,
    topic TEXT NOT NULL UNIQUE -- a secret: anyone who knows it can read the alerts
)"""


class NotifyError(Exception):
    """ntfy didn't take the message."""


def send(
    client: httpx.Client,
    topic: str,
    title: str,
    message: str,
    click: str | None = None,
    priority: str = "high",
) -> None:
    headers = {"Title": title, "Tags": "bus", "Priority": priority}
    if click:
        headers["Click"] = click
    # httpx's errors show the URL, and the URL has the topic in it. Errors end
    # up in the logs, so swap them for ones that don't say the topic.
    try:
        response = client.post(f"{NTFY_URL}/{topic}", content=message, headers=headers)
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        raise NotifyError(f"ntfy refused it: {error.response.status_code}") from None
    except httpx.HTTPError as error:
        raise NotifyError(f"couldn't reach ntfy: {type(error).__name__}") from None


def send_test(client: httpx.Client, topic: str, click: str | None = None) -> None:
    send(client, topic, "Bus Alarm", "Notifications work!", click)


def shortcut_link(name: str) -> str:
    """A link that runs one of your iPhone Shortcuts when you tap the notification."""
    return f"shortcuts://run-shortcut?name={quote(name)}"


def new_topic(conn: sqlite3.Connection, user_id: str) -> str:
    """Give the user a new topic, replacing their old one. Anyone who knows a
    topic's name can read it on ntfy.sh, so it's long and random like a password."""
    topic = f"bus-alarm-{secrets.token_urlsafe(18)}"
    save_topic(conn, user_id, topic)
    return topic


def save_topic(conn: sqlite3.Connection, user_id: str, topic: str) -> None:
    with conn:
        conn.execute(
            """INSERT INTO ntfy_topics (user_id, topic) VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET topic = excluded.topic""",
            (user_id, topic),
        )


def topic_for(conn: sqlite3.Connection, user_id: str) -> str | None:
    row = conn.execute(
        "SELECT topic FROM ntfy_topics WHERE user_id = ?", (user_id,)
    ).fetchone()
    return row[0] if row else None
