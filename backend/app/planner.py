import sqlite3
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from app.gtfs import Departure, departures
from app.profiles import Journey

MAX_JOURNEY = timedelta(hours=3)


@dataclass(frozen=True)
class Plan:
    journey: str
    leave_at: datetime
    departure: Departure


def latest_departure(
    conn: sqlite3.Connection, journey: Journey, start: datetime
) -> Plan | None:
    deadline = start - timedelta(
        minutes=journey.minutes_from_stop + journey.buffer_minutes
    )
    day = start.date()
    candidates = [
        trip
        for service_day in (day - timedelta(days=1), day)
        for trip in departures(conn, journey.board, journey.alight, service_day)
        if start - MAX_JOURNEY <= trip.departs and trip.arrives <= deadline
    ]
    if not candidates:
        return None
    best = max(candidates, key=lambda trip: trip.departs)
    return Plan(
        journey=journey.label,
        leave_at=best.departs - timedelta(minutes=journey.minutes_to_stop),
        departure=best,
    )


def plan(
    conn: sqlite3.Connection, journeys: list[Journey], start: datetime
) -> Plan | None:
    options = [latest_departure(conn, journey, start) for journey in journeys]
    return max(
        (option for option in options if option is not None),
        key=lambda option: option.leave_at,
        default=None,
    )


def alarm_time(leave_at: datetime) -> time:
    return leave_at.time().replace(second=0, microsecond=0)
