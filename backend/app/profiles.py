import sqlite3
from datetime import date, datetime, time
from enum import StrEnum
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, Field, field_validator

DUBLIN = ZoneInfo("Europe/Dublin")
SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY,
    profile TEXT NOT NULL -- the whole Profile as JSON
)
"""


class Shift(StrEnum):
    MORNING = "morning"
    EVENING = "evening"


class Weekday(StrEnum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"

    @classmethod
    def of(cls, day: date) -> Weekday:
        return list(cls)[day.weekday()]


class ShiftTimes(BaseModel):
    default: time
    overrides: dict[Weekday, time] = {}

    def start_on(self, day: date) -> datetime:
        start = self.overrides.get(Weekday.of(day), self.default)
        return datetime.combine(day, start, tzinfo=DUBLIN)


class Journey(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    board: str
    alight: str
    minutes_to_stop: int = Field(ge=0, le=120)
    minutes_from_stop: int = Field(ge=0, le=120)
    buffer_minutes: int = Field(default=0, ge=0, le=120)
    live: bool = True


class Profile(BaseModel):
    name: str
    shifts: dict[Shift, ShiftTimes]
    journeys: list[Journey] = Field(min_length=1, max_length=10)
    shortcuts: dict[Shift, str] = {}

    @field_validator("shifts")
    @classmethod
    def every_shift_has_times(
        cls, shifts: dict[Shift, ShiftTimes]
    ) -> dict[Shift, ShiftTimes]:
        missing = [shift.value for shift in Shift if shift not in shifts]
        if missing:
            raise ValueError(f"missing times for: {', '.join(missing)}")
        return shifts

    def stop_ids(self) -> set[str]:
        return {stop for j in self.journeys for stop in (j.board, j.alight)}


def load_profile(path: Path) -> Profile:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return Profile.model_validate(data)


def save_profile(conn: sqlite3.Connection, user_id: str, profile: Profile) -> None:
    with conn:
        conn.execute(
            """INSERT INTO profiles (user_id, profile) VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET profile = excluded.profile""",
            (user_id, profile.model_dump_json()),
        )


def get_profile(conn: sqlite3.Connection, user_id: str) -> Profile | None:
    row = conn.execute(
        "SELECT profile FROM profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    return Profile.model_validate_json(row[0]) if row else None


def all_stop_ids(conn: sqlite3.Connection) -> set[str]:
    """Every stop in anyone's profile: the timetables only keep trips for these."""
    rows = conn.execute("SELECT profile FROM profiles").fetchall()
    return {
        stop
        for (profile,) in rows
        for stop in Profile.model_validate_json(profile).stop_ids()
    }
