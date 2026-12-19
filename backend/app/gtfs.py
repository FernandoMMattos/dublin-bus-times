import csv
import io
import sqlite3
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple

from app.profiles import DUBLIN


def read_table(feed: Path, name: str) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(feed) as archive, archive.open(f"{name}.txt") as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        yield from csv.DictReader(text)


@dataclass(frozen=True)
class Service:
    route: str
    towards: str


@dataclass(frozen=True)
class Stop:
    id: str
    code: str
    name: str
    serves: tuple[Service, ...] = ()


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
    end_date TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS gtfs_calendar_dates (
    service_id TEXT NOT NULL,
    date TEXT NOT NULL,
    exception_type INTEGER NOT NULL,
    PRIMARY KEY (service_id, date))""",
    """CREATE TABLE IF NOT EXISTS gtfs_stops (
    stop_id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    name TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS gtfs_stop_routes (
    stop_id TEXT NOT NULL,
    route TEXT NOT NULL,
    towards TEXT NOT NULL,
    PRIMARY KEY (stop_id, route, towards))""",
]

TABLES = [
    "gtfs_stop_times",
    "gtfs_trips",
    "gtfs_calendar",
    "gtfs_calendar_dates",
    "gtfs_stops",
    "gtfs_stop_routes",
]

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


@dataclass(frozen=True)
class _FeedRows:
    """One feed's rows, read and ready to insert."""

    stop_times: list[tuple]
    trips: list[tuple]
    calendar: list[tuple]
    calendar_dates: list[tuple]
    stops: list[tuple]
    stop_routes: list[tuple]


def load_feeds(
    conn: sqlite3.Connection, feeds: list[Path], stop_ids: set[str]
) -> dict[str, int]:
    # Reading takes about 20 s, writing well under one. Reading first keeps the
    # database free for alarms and schedule changes in the meantime.
    feed_rows = {feed.stem: _read_feed(feed, stop_ids) for feed in feeds}
    counts = {name: len(rows.trips) for name, rows in feed_rows.items()}
    if stop_ids and not any(counts.values()):
        raise NoTripsError("no trips serve these stops")

    with conn:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        for rows in feed_rows.values():
            _insert(conn, rows)
    return counts


def _insert(conn: sqlite3.Connection, rows: _FeedRows) -> None:
    conn.executemany(
        "INSERT INTO gtfs_stop_times VALUES (?, ?, ?, ?, ?)", rows.stop_times
    )
    conn.executemany("INSERT INTO gtfs_trips VALUES (?, ?, ?, ?)", rows.trips)
    conn.executemany("INSERT INTO gtfs_calendar VALUES (?, ?, ?, ?)", rows.calendar)
    conn.executemany(
        "INSERT INTO gtfs_calendar_dates VALUES (?, ?, ?)", rows.calendar_dates
    )
    # A stop in more than one feed is saved once, with the routes from all of them.
    conn.executemany("INSERT OR IGNORE INTO gtfs_stops VALUES (?, ?, ?)", rows.stops)
    conn.executemany(
        "INSERT OR IGNORE INTO gtfs_stop_routes VALUES (?, ?, ?)", rows.stop_routes
    )


class _Trip(NamedTuple):
    service_id: str
    route: str
    headsign: str


def _read_feed(feed: Path, stop_ids: set[str]) -> _FeedRows:
    def ns(value: str) -> str:
        return f"{feed.stem}:{value}"

    routes = {
        row["route_id"]: row["route_short_name"] for row in read_table(feed, "routes")
    }
    all_trips = {
        row["trip_id"]: _Trip(
            row["service_id"], routes[row["route_id"]], row.get("trip_headsign", "")
        )
        for row in read_table(feed, "trips")
    }

    stop_times = []
    serves: dict[str, set[tuple[str, str]]] = {}
    for row in read_table(feed, "stop_times"):
        trip = all_trips[row["trip_id"]]
        boardable = serves.setdefault(row["stop_id"], set())
        if row.get("pickup_type") != "1":  # 1 = no boarding, like the end of the line
            boardable.add((trip.route, trip.headsign))
        if row["stop_id"] in stop_ids:
            stop_times.append(row)

    trips = {row["trip_id"]: all_trips[row["trip_id"]] for row in stop_times}
    service_ids = {trip.service_id for trip in trips.values()}

    return _FeedRows(
        stop_times=[
            (
                ns(row["trip_id"]),
                row["stop_id"],
                int(row["stop_sequence"]),
                parse_time(row["arrival_time"]),
                parse_time(row["departure_time"]),
            )
            for row in stop_times
        ],
        trips=[
            (ns(trip_id), ns(trip.service_id), trip.route, trip.headsign)
            for trip_id, trip in trips.items()
        ],
        calendar=[
            (
                ns(row["service_id"]),
                "".join(row[day] for day in WEEKDAYS),
                parse_date(row["start_date"]),
                parse_date(row["end_date"]),
            )
            for row in read_table(feed, "calendar")
            if row["service_id"] in service_ids
        ],
        calendar_dates=[
            (ns(row["service_id"]), parse_date(row["date"]), int(row["exception_type"]))
            for row in read_table(feed, "calendar_dates")
            if row["service_id"] in service_ids
        ],
        stops=[
            (row["stop_id"], row.get("stop_code", ""), row["stop_name"])
            for row in read_table(feed, "stops")
            if row["stop_id"] in serves
        ],
        stop_routes=[
            (stop_id, route, towards)
            for stop_id, pairs in serves.items()
            for route, towards in pairs
        ],
    )


def search_stops(conn: sqlite3.Connection, query: str, limit: int = 20) -> list[Stop]:
    """Stops whose code is the query, then names that start with it, then the rest."""
    query = query.strip().lower()
    if not query:
        return []
    rows = conn.execute(
        """
        SELECT stop_id, code, name FROM gtfs_stops
        WHERE code = :query OR instr(lower(name), :query) > 0
        ORDER BY code != :query, instr(lower(name), :query) != 1, name, code
        LIMIT :limit""",
        {"query": query, "limit": limit},
    ).fetchall()
    return [
        Stop(id=stop_id, code=code, name=name, serves=_serves(conn, stop_id))
        for stop_id, code, name in rows
    ]


def get_stop(conn: sqlite3.Connection, stop_id: str) -> Stop | None:
    row = conn.execute(
        "SELECT code, name FROM gtfs_stops WHERE stop_id = ?", (stop_id,)
    ).fetchone()
    if row is None:
        return None
    code, name = row
    return Stop(id=stop_id, code=code, name=name, serves=_serves(conn, stop_id))


def _serves(conn: sqlite3.Connection, stop_id: str) -> tuple[Service, ...]:
    rows = conn.execute(
        "SELECT route, towards FROM gtfs_stop_routes WHERE stop_id = ? "
        "ORDER BY route, towards",
        (stop_id,),
    ).fetchall()
    return tuple(Service(route, towards) for route, towards in rows)


def unknown_stops(conn: sqlite3.Connection, stop_ids: set[str]) -> set[str]:
    """The stops that aren't in any feed."""
    marks = ", ".join("?" for _ in stop_ids)
    rows = conn.execute(
        f"SELECT stop_id FROM gtfs_stops WHERE stop_id IN ({marks})", list(stop_ids)
    ).fetchall()
    return stop_ids - {stop_id for (stop_id,) in rows}


def unloaded_stops(conn: sqlite3.Connection, stop_ids: set[str]) -> set[str]:
    """The stops that are in a feed but have no times loaded yet."""
    marks = ", ".join("?" for _ in stop_ids)
    rows = conn.execute(
        f"""
        SELECT stop_id FROM gtfs_stops
        WHERE stop_id IN ({marks})
        AND stop_id NOT IN (SELECT stop_id FROM gtfs_stop_times)""",
        list(stop_ids),
    ).fetchall()
    return {stop_id for (stop_id,) in rows}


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
