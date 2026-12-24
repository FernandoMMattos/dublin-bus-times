"""Read the weekly schedule email from Bizimply: when each day's shift starts."""

import re
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta

# 28/12/2026 - 03/01/2027, near the top: the week the email covers.
WEEK = re.compile(r"(\d{2}/\d{2}/\d{4}) - (\d{2}/\d{2}/\d{4})")
# Tuesday - 29/12, the first line of each day. It has no year.
DAY = re.compile(r"\w+ - (\d{2})/(\d{2})")
# 14:00 - 22:00, a shift. Only the start matters.
SHIFT = re.compile(r"(\d{1,2}:\d{2}) - \d{1,2}:\d{2}")
# What a day without a shift says.
DAY_OFF = ("No Shifts", "UNAVAILABLE")


class UnreadableEmail(ValueError):
    """The email isn't a schedule, or says something we don't know."""


def read_schedule_email(text: str) -> dict[date, time | None]:
    """Each day in the email with its first shift's start, or None if it's off."""
    week = WEEK.search(text)
    if week is None:
        raise UnreadableEmail("no week dates")
    first, last = (datetime.strptime(day, "%d/%m/%Y").date() for day in week.groups())
    # The days only say day and month, so find each one's year from the week.
    days_in_week = {(day.day, day.month): day for day in days_from(first, last)}

    starts: dict[date, time | None] = {}
    for lines in blocks(text):
        heading = DAY.fullmatch(lines[0])
        if heading is None:
            continue  # the greeting at the top
        day = days_in_week.get((int(heading[1]), int(heading[2])))
        if day is None:
            raise UnreadableEmail(f"{lines[0]} isn't in the week")
        rest = " ".join(lines[1:])
        if shifts := SHIFT.findall(rest):
            starts[day] = min(datetime.strptime(s, "%H:%M").time() for s in shifts)
        elif any(word in rest for word in DAY_OFF):
            starts[day] = None
        else:
            raise UnreadableEmail(f"can't tell what {lines[0]} says")

    if not starts:
        raise UnreadableEmail("no days")
    return starts


def blocks(text: str) -> Iterator[list[str]]:
    """The lines between each row of dashes, without blank ones."""
    lines: list[str] = []
    for line in text.splitlines():
        # strip also takes off the \r that emails often end lines with.
        line = line.strip()
        if line and set(line) == {"-"}:
            if lines:
                yield lines
            lines = []
        elif line:
            lines.append(line)
    if lines:
        yield lines


def days_from(first: date, last: date) -> Iterator[date]:
    day = first
    while day <= last:
        yield day
        day += timedelta(days=1)
