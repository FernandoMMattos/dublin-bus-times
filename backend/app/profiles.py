from datetime import date, datetime, time
from enum import StrEnum
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel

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


class Profile(BaseModel):
    name: str
    shifts: dict[Shift, ShiftTimes]


def load_profile(path: Path) -> Profile:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return Profile.model_validate(data)
