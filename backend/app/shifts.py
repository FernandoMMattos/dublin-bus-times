from datetime import date, datetime, time
from enum import StrEnum
from zoneinfo import ZoneInfo

DUBLIN = ZoneInfo("Europe/Dublin")
SUNDAY = 6

class Shift(StrEnum):
  MORNING = "morning"
  EVENING = "evening"

def shift_start(shift: Shift, day: date) -> datetime:
  if shift is Shift.MORNING:
    start = time(8, 0) if day.weekday() == SUNDAY else time(7, 0)
  else:
    start = time(14, 0)
  return datetime.combine(day, start, tzinfo=DUBLIN)