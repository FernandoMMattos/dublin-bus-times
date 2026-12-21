import logging
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from app.planner import Plan
from app.profiles import Shift

MIN_CHANGE = timedelta(minutes=2)
CHECK_EVERY = 60

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
    user_id TEXT NOT NULL,
    day TEXT NOT NULL,
    slot TEXT NOT NULL,
    alarm_at TEXT NOT NULL, --ISO date and time with the UTC offset
    PRIMARY KEY (user_id, day, slot))
"""


@dataclass(frozen=True)
class Watch:
    """An alarm the phone has set, which we keep checking until it rings."""

    user_id: str
    day: date
    slot: Shift
    alarm_at: datetime


def save_watch(conn: sqlite3.Connection, watch: Watch) -> None:
    with conn:
        conn.execute(
            """INSERT INTO watches (user_id, day, slot, alarm_at) VALUES (?, ?, ?, ?)
            ON CONFLICT (user_id, day, slot) DO UPDATE SET alarm_at = excluded.alarm_at""",
            (
                watch.user_id,
                watch.day.isoformat(),
                watch.slot.value,
                watch.alarm_at.isoformat(),
            ),
        )


def load_watches(conn: sqlite3.Connection) -> list[Watch]:
    rows = conn.execute("SELECT user_id, day, slot, alarm_at FROM watches").fetchall()
    return [
        Watch(user_id, date.fromisoformat(day), Shift(slot), datetime.fromisoformat(at))
        for user_id, day, slot, at in rows
    ]


def stop_watching(conn: sqlite3.Connection, watch: Watch) -> None:
    with conn:
        conn.execute(
            "DELETE FROM watches WHERE user_id = ? AND day = ? AND slot = ?",
            (watch.user_id, watch.day.isoformat(), watch.slot.value),
        )


def rings_at(plan: Plan) -> datetime:
    """The alarm rings on the minute, so drop the seconds."""
    return plan.leave_at.replace(second=0, microsecond=0)


def check_watches(
    conn: sqlite3.Connection,
    now: datetime,
    replan: Callable[[Watch], Plan | None],
    notify: Callable[[Watch, str, str, str | None], None],
    shortcut: Callable[[Watch], str | None],
) -> None:
    """Plan each watched alarm again and warn if it should now ring earlier."""
    for watch in load_watches(conn):
        if now >= watch.alarm_at:
            stop_watching(conn, watch)
            continue
        try:
            best = replan(watch)
        except Exception:
            logger.exception("could not re-plan %s", watch)
            continue

        if best is None:
            notify(
                watch,
                "No bus gets you there in time",
                "Nothing gets you to work on time any more. "
                f"Your alarm is set for {watch.alarm_at:%H:%M}.",
                None,
            )
            stop_watching(conn, watch)
            continue

        new_alarm = rings_at(best)
        if watch.alarm_at - new_alarm >= MIN_CHANGE:
            when = "now" if new_alarm <= now else f"at {new_alarm:%H:%M}"
            trip = best.departure
            link = shortcut(watch)
            tap = " Tap to move it." if link else ""
            notify(
                watch,
                f"Leave {when}",
                f"Take the {trip.route} at {trip.departs:%H:%M}. "
                f"Your alarm is set for {watch.alarm_at:%H:%M}.{tap}",
                link,
            )
            save_watch(conn, replace(watch, alarm_at=new_alarm))


def watch_forever(
    stop: threading.Event, check: Callable[[], None], every: float = CHECK_EVERY
) -> None:
    while not stop.wait(every):
        try:
            check()
        except Exception:
            logger.exception("alarm check failed")
