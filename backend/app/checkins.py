import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.planner import Plan
from app.watch import rings_at

# Long enough to tap the warning and get the real alarm set while you're
# getting ready.
WARN_BEFORE = timedelta(minutes=30)

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS checkins (
    user_id TEXT PRIMARY KEY,
    day TEXT NOT NULL, -- the last day the phone asked for a plan, ISO date
    warned_on TEXT -- the last day we warned that it hadn't, ISO date
)"""


@dataclass(frozen=True)
class Checkin:
    """The last day someone's phone asked for a plan."""

    user_id: str
    day: date
    warned_on: date | None


def check_in(conn: sqlite3.Connection, user_id: str, day: date) -> None:
    with conn:
        conn.execute(
            """INSERT INTO checkins (user_id, day) VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET day = excluded.day""",
            (user_id, day.isoformat()),
        )


def load_checkins(conn: sqlite3.Connection) -> list[Checkin]:
    rows = conn.execute("SELECT user_id, day, warned_on FROM checkins").fetchall()
    return [
        Checkin(
            user_id,
            date.fromisoformat(day),
            date.fromisoformat(warned_on) if warned_on else None,
        )
        for user_id, day, warned_on in rows
    ]


def mark_warned(conn: sqlite3.Connection, user_id: str, day: date) -> None:
    with conn:
        conn.execute(
            "UPDATE checkins SET warned_on = ? WHERE user_id = ?",
            (day.isoformat(), user_id),
        )


def check_runs(
    conn: sqlite3.Connection,
    now: datetime,
    plan_today: Callable[[str], Plan | None],
    notify: Callable[[str, str, str], None],
) -> None:
    """Warn anyone whose phone hasn't asked for today's plan by 30 minutes
    before they should leave: the automation didn't run, so no alarm is set.
    Phones that never asked are left alone, as they aren't set up yet."""
    today = now.date()
    for checkin in load_checkins(conn):
        if today in (checkin.day, checkin.warned_on):
            continue
        try:
            best = plan_today(checkin.user_id)
        except Exception:
            logger.exception("could not plan today for %s", checkin.user_id)
            continue
        if best is None:
            continue

        leave = rings_at(best)
        if not leave - WARN_BEFORE <= now < leave:
            continue
        trip = best.departure
        notify(
            checkin.user_id,
            "Your bus alarm isn't set",
            "Your phone didn't ask for today's plan. "
            f"Leave at {leave:%H:%M} for the {trip.route} at {trip.departs:%H:%M}. "
            "Tap to set the alarm.",
        )
        mark_warned(conn, checkin.user_id, today)
        logger.info("warned %s that their alarm automation didn't run", checkin.user_id)
