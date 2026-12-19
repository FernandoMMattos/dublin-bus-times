from datetime import date, datetime, time
from enum import StrEnum
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, Field

DUBLIN = ZoneInfo("Europe/Dublin")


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
    label: str
    board: str
    alight: str
    minutes_to_stop: int = Field(ge=0)
    minutes_from_stop: int = Field(ge=0)
    buffer_minutes: int = Field(default=0, ge=0)
    live: bool = True


class Profile(BaseModel):
    name: str
    shifts: dict[Shift, ShiftTimes]
    journeys: list[Journey] = Field(min_length=1)
    shortcuts: dict[Shift, str] = {}

    def stop_ids(self) -> set[str]:
        return {stop for j in self.journeys for stop in (j.board, j.alight)}


def load_profile(path: Path) -> Profile:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return Profile.model_validate(data)
