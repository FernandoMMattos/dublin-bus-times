import sqlite3
from datetime import date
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
