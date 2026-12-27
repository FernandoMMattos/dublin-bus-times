"""Notice when the server was down, so the app can say so once it's back.

While the server runs it saves the time every minute. When it starts, a long
gap since the last saved time means it was down."""

import logging
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

logger = logging.getLogger(__name__)

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS heartbeat (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS outages (
    started TEXT NOT NULL,
    ended TEXT NOT NULL)""",
]

BEAT_EVERY = 60

# A deploy restarts the server in well under a minute, so shorter gaps
# aren't outages.
MIN_OUTAGE = timedelta(minutes=5)

SHOW_FOR = timedelta(days=1)


@dataclass(frozen=True)
class Outage:
    started: datetime
    ended: datetime


def utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


def beat(conn: sqlite3.Connection, now: datetime) -> None:
    with conn:
        conn.execute(
            "INSERT INTO heartbeat (id, at) VALUES (1, ?) "
            "ON CONFLICT (id) DO UPDATE SET at = excluded.at",
            (utc(now),),
        )


def note_start(conn: sqlite3.Connection, now: datetime) -> Outage | None:
    """Save the time since the last heartbeat as an outage, if it was long."""
    row = conn.execute("SELECT at FROM heartbeat").fetchone()
    outage = None
    if row is not None:
        last = datetime.fromisoformat(row[0])
        if now - last >= MIN_OUTAGE:
            outage = Outage(started=last, ended=now.astimezone(UTC))
            with conn:
                conn.execute(
                    "INSERT INTO outages (started, ended) VALUES (?, ?)",
                    (utc(last), utc(now)),
                )
    beat(conn, now)
    return outage


def last_outage(conn: sqlite3.Connection, now: datetime) -> Outage | None:
    """The latest outage, if it ended less than SHOW_FOR ago."""
    row = conn.execute(
        "SELECT started, ended FROM outages WHERE ended > ? "
        "ORDER BY ended DESC LIMIT 1",
        (utc(now - SHOW_FOR),),
    ).fetchone()
    if row is None:
        return None
    return Outage(
        started=datetime.fromisoformat(row[0]), ended=datetime.fromisoformat(row[1])
    )


def beat_forever(
    stop: threading.Event, beat: Callable[[], None], every: float = BEAT_EVERY
) -> None:
    while not stop.wait(every):
        try:
            beat()
        except Exception:
            logger.exception("heartbeat failed")
