import csv
import io
import sqlite3
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from app.profiles import DUBLIN


def read_table(feed: Path, name: str) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(feed) as archive, archive.open(f"{name}.txt") as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        yield from csv.DictReader(text)


@dataclass(frozen=True)
class Stop:
    id: str
    code: str
    name: str


def find_stops(feed: Path, query: str) -> list[Stop]:
    query = query.strip().lower()
    return [
        Stop(id=row["stop_id"], code=row.get("stop_code", ""), name=row["stop_name"])
        for row in read_table(feed, "stops")
        if query == row.get("stop_code", "") or query in row["stop_name"].lower()
    ]


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS gtfs_trips(
    trip_id TEXT PRIMARY KEY,
    service_id TEXT NOT NULL,
    route TEXT NOT NULL,
    headsign TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS gtfs_stop_times (
    trip_id TEXT NOT NULL,
    stop_id TEXT NOT NULL,
    stop_sequence INTEGER NOT NULL,
    arrival INTEGER NOT NULL,
    departure INTEGER NOT NULL,
    PRIMARY KEY (trip_id, stop_sequence))""",
    """CREATE TABLE IF NOT EXISTS gtfs_calendar (
    service_id TEXT PRIMARY KEY,
    days TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS gtfs_calendar_dates (
    service_id TEXT NOT NULL,
    date TEXT NOT NULL,
    exception_type INTEGER NOT NULL,
    PRIMARY KEY (service_id, date))""",
]
TABLES = ["gtfs_stop_times", "gtfs_trips", "gtfs_calendar", "gtfs_calendar_dates"]
WEEKDAYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


def parse_time(value: str) -> str:
    hours, minutes, seconds = (int(part) for part in value.strip().split(":"))
    return hours * 3600 + minutes * 60 + seconds


def parse_date(value: str) -> str:
    return datetime.strptime(value, "%Y%m%d").date().isoformat()


class NoTripsError(Exception):
    """None of the feeds has a trip serving the given stops."""


def load_feeds(
    conn: sqlite3.Connection, feeds: list[Path], stop_ids: set[str]
) -> dict[str, int]:
    with conn:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        counts = {feed.stem: _load_feed(conn, feed, stop_ids) for feed in feeds}
        if not any(counts.values()):
            raise NoTripsError("no trips serve these stops")
    return counts


def _load_feed(conn: sqlite3.Connection, feed: Path, stop_ids: set[str]) -> int:
    def ns(value: str) -> str:
        return f"{feed.stem}:{value}"

    stop_times = [
        row for row in read_table(feed, "stop_times") if row["stop_id"] in stop_ids
    ]
    trips_ids = {row["trip_id"] for row in stop_times}
    trips = [row for row in read_table(feed, "trips") if row["trip_id"] in trips_ids]
    service_ids = {row["service_id"] for row in trips}
    routes = {
        row["route_id"]: row["route_short_name"] for row in read_table(feed, "routes")
    }

    conn.executemany(
        "INSERT INTO gtfs_stop_times VALUES (?, ?, ?, ?, ?)",
        [
            (
                ns(row["trip_id"]),
                row["stop_id"],
                int(row["stop_sequence"]),
                parse_time(row["arrival_time"]),
                parse_time(row["departure_time"]),
            )
            for row in stop_times
        ],
    )
    conn.executemany(
        "INSERT INTO gtfs_trips VALUES (?, ?, ?, ?)",
        [
            (
                ns(row["trip_id"]),
                ns(row["service_id"]),
                routes[row["route_id"]],
                row.get("trip_headsign", ""),
            )
            for row in trips
        ],
    )
    conn.executemany(
        "INSERT INTO gtfs_calendar VALUES (?, ?, ?, ?)",
        [
            (
                ns(row["service_id"]),
                "".join(row[day] for day in WEEKDAYS),
                parse_date(row["start_date"]),
                parse_date(row["end_date"]),
            )
            for row in read_table(feed, "calendar")
            if row["service_id"] in service_ids
        ],
    )
    conn.executemany(
        "INSERT INTO gtfs_calendar_dates VALUES (?, ?, ?)",
        [
            (ns(row["service_id"]), parse_date(row["date"]), int(row["exception_type"]))
            for row in read_table(feed, "calendar_dates")
            if row["service_id"] in service_ids
        ],
    )
    return len(trips)


def services_on(conn: sqlite3.Connection, day: date) -> set[str]:
    rows = conn.execute(
        """
        SELECT service_id FROM gtfs_calendar
        WHERE :day BETWEEN start_date AND end_date AND substr(days, :weekday, 1) = '1'
        UNION
        SELECT service_id FROM gtfs_calendar_dates
        WHERE date = :day AND exception_type = 1
        EXCEPT
        SELECT service_id FROM gtfs_calendar_dates
        WHERE date = :day AND exception_type = 2
        """,
        {"day": day.isoformat(), "weekday": day.weekday() + 1},
    ).fetchall()
    return {service_id for (service_id,) in rows}


@dataclass(frozen=True)
class Departure:
    trip_id: str
    board_seq: int
    alight_seq: int
    route: str
    headsign: str
    departs: datetime
    arrives: datetime


def service_time(day: date, seconds: int) -> datetime:
    noon = datetime.combine(day, time(12), tzinfo=DUBLIN)
    start = noon.astimezone(UTC) - timedelta(hours=12)
    return (start + timedelta(seconds=seconds)).astimezone(DUBLIN)


def departures(
    conn: sqlite3.Connection, board: str, alight: str, day: date
) -> list[Departure]:
    services = services_on(conn, day)
    marks = ", ".join("?" for _ in services)
    rows = conn.execute(
        f"""
        SELECT b.trip_id, b.stop_sequence, a.stop_sequence, t.route, t.headsign, b.departure, a.arrival
        FROM gtfs_stop_times AS b
        JOIN gtfs_stop_times AS a
        ON a.trip_id = b.trip_id AND a.stop_sequence > b.stop_sequence
        JOIN gtfs_trips AS t ON t.trip_id = b.trip_id
        WHERE b.stop_id = ? AND a.stop_id = ? AND t.service_id IN ({marks})
        ORDER BY b.departure
        """,
        [board, alight, *services],
    ).fetchall()
    return [
        Departure(
            trip_id=trip_id.partition(":")[2],
            board_seq=board_seq,
            alight_seq=alight_seq,
            route=route,
            headsign=headsign,
            departs=service_time(day, dep),
            arrives=service_time(day, arr),
        )
        for trip_id, board_seq, alight_seq, route, headsign, dep, arr in rows
    ]
