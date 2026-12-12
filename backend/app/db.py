import os
import sqlite3
from collections.abc import Iterator

from app.schedule import init_db

DB_PATH = os.environ.get("DB_PATH", "bus_alarm.db")


def get_db() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    try:
        init_db(conn)
        yield conn
    finally:
        conn.close()
