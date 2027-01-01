import os
import sqlite3
from collections.abc import Iterator

from app import (
    auth,
    checkins,
    gtfs,
    inbound,
    invites,
    names,
    notify,
    passkeys,
    profiles,
    schedule,
    sessions,
    uptime,
    watch,
)

DB_PATH = os.environ.get("DB_PATH", "bus_alarm.db")


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(schedule.SCHEMA)
    conn.execute(schedule.EMAIL_SCHEMA)
    conn.execute(auth.SCHEMA)
    conn.execute(sessions.SCHEMA)
    conn.execute(invites.SCHEMA)
    for statement in passkeys.SCHEMA:
        conn.execute(statement)
    conn.execute(profiles.SCHEMA)
    conn.execute(watch.SCHEMA)
    conn.execute(notify.SCHEMA)
    conn.execute(names.SCHEMA)
    conn.execute(inbound.SCHEMA)
    inbound.link_not_code(conn)
    conn.execute(checkins.SCHEMA)
    for statement in uptime.SCHEMA:
        conn.execute(statement)
    for statement in gtfs.SCHEMA:
        conn.execute(statement)


def get_db() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    try:
        init_db(conn)
        yield conn
    finally:
        conn.close()
