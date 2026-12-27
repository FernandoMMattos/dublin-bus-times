import sqlite3
from datetime import date, time
from enum import StrEnum


class DayPlan(StrEnum):
    MORNING = "morning"
    EVENING = "evening"
    OFF = "off"


SCHEMA = """
CREATE TABLE IF NOT EXISTS schedule (
user_id TEXT NOT NULL,
day TEXT NOT NULL, -- ISO date, e.g. 2026-12-14
plan TEXT NOT NULL CHECK (plan IN ('morning', 'evening', 'off')),
PRIMARY KEY (user_id, day))
"""

# What the last schedule email said about each day. It's kept apart from the
# week, so the next email can be compared with it, not with changes by hand.
EMAIL_SCHEMA = """
CREATE TABLE IF NOT EXISTS email_days (
user_id TEXT NOT NULL,
day TEXT NOT NULL, -- ISO date, e.g. 2026-12-14
start TEXT, -- e.g. 11:00, or NULL for a day off
PRIMARY KEY (user_id, day))"""

# Shifts that start earlier go to the morning run at 05:30, which can set an
# alarm for any time later that day. The 12:30 run would be too late for them.
EVENING_FROM = time(14, 0)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(SCHEMA)


def save_days(
    conn: sqlite3.Connection, user_id: str, days: dict[date, DayPlan]
) -> None:
    with conn:
        conn.executemany(
            """INSERT INTO schedule (user_id, day, plan) VALUES (?, ?, ?)
            ON CONFLICT (user_id, day) DO UPDATE SET plan = excluded.plan""",
            [(user_id, day.isoformat(), plan.value) for day, plan in days.items()],
        )


def get_days(
    conn: sqlite3.Connection, user_id: str, start: date, end: date
) -> dict[date, DayPlan]:
    rows = conn.execute(
        """SELECT day, plan FROM schedule WHERE user_id = ? AND day BETWEEN ? AND ? ORDER BY day""",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return {date.fromisoformat(day): DayPlan(plan) for day, plan in rows}


def plan_for(start: time | None) -> DayPlan:
    """Morning, evening or off, for a day that starts at this time"""
    if start is None:
        return DayPlan.OFF
    return DayPlan.MORNING if start < EVENING_FROM else DayPlan.EVENING


def save_email_days(
    conn: sqlite3.Connection, user_id: str, starts: dict[date, time | None]
) -> dict[date, DayPlan]:
    """Save what an email says and put the days it changed in the week.

    A day the email says the same about as the last one keeps whatever was
    picked by hand, like a shift swapped with someone. Returns the changes.
    """
    last = get_email_days(conn, user_id, min(starts), max(starts))
    changed = {
        day: plan_for(start)
        for day, start in starts.items()
        if day not in last or last[day] != start
    }
    save_days(conn, user_id, changed)
    with conn:
        conn.executemany(
            """INSERT INTO email_days (user_id, day, start) VALUES (?, ?, ?)
            ON CONFLICT (user_id, day) DO UPDATE SET start = excluded.start""",
            [
                (user_id, day.isoformat(), None if start is None else f"{start:%H:%M}")
                for day, start in starts.items()
            ],
        )
    return changed


def get_email_days(
    conn: sqlite3.Connection, user_id: str, start: date, end: date
) -> dict[date, time | None]:
    rows = conn.execute(
        """SELECT day, start FROM email_days
        WHERE user_id = ? AND day BETWEEN ? AND ?""",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return {
        date.fromisoformat(day): None if at is None else time.fromisoformat(at)
        for day, at in rows
    }
