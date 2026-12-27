import sqlite3
import threading
from datetime import UTC, datetime

from app.uptime import Outage, beat, beat_forever, last_outage, note_start


def at(hour: int, minute: int = 0, day: int = 14) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def test_the_first_start_is_not_an_outage(conn):
    assert note_start(conn, at(5)) is None
    assert last_outage(conn, at(5)) is None


def test_a_quick_restart_is_not_an_outage(conn):
    beat(conn, at(5))

    assert note_start(conn, at(5, 4)) is None
    assert last_outage(conn, at(5, 4)) is None


def test_a_long_gap_is_an_outage(conn):
    beat(conn, at(5))

    outage = note_start(conn, at(5, 40))

    assert outage == Outage(started=at(5), ended=at(5, 40))
    assert last_outage(conn, at(9)) == outage


def test_starting_counts_as_a_heartbeat(conn):
    beat(conn, at(5))
    note_start(conn, at(5, 40))

    assert note_start(conn, at(5, 42)) is None


def test_an_outage_shows_for_a_day(conn):
    beat(conn, at(5))
    note_start(conn, at(5, 40))

    assert last_outage(conn, at(5, 39, day=15)) is not None
    assert last_outage(conn, at(5, 40, day=15)) is None


def test_only_the_latest_outage_shows(conn):
    beat(conn, at(5))
    note_start(conn, at(5, 40))
    beat(conn, at(8))
    note_start(conn, at(9))

    assert last_outage(conn, at(10)) == Outage(started=at(8), ended=at(9))


def test_heartbeats_survive_a_failed_write(caplog):
    stop = threading.Event()
    calls = []

    def flaky_beat():
        calls.append(len(calls))
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        stop.set()

    beat_forever(stop, flaky_beat, every=0)

    assert calls == [0, 1]
    assert "heartbeat failed" in caplog.text
