import zipfile
from datetime import date, datetime

import pytest

from app.gtfs import (
    Departure,
    departures,
    find_stops,
    load_feeds,
    parse_date,
    parse_time,
    read_table,
    service_time,
    services_on,
)
from app.profiles import DUBLIN

STOPS = (
    "\ufeffstop_id,stop_code,stop_name,stop_lat,stop_lon\n"
    "TEST0001,101,Main Street,53.35,-6.26\n"
    "TEST0002,1010,Upper Main Street,53.36,-6.26\n"
    'TEST0003,202,"Bridge Road, Northside",53.34,-6.25\n'
    "LUAS0001,,Harbour Square,53.34,-6.24\n"
)

STOP_TIMES = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
    "T1,06:30:00,06:30:00,HOME,1\n"
    "T1,06:40:00,06:40:00,MIDDLE,2\n"
    "T1,06:52:00,06:52:00,WORK,3\n"
    "T2,25:10:00,25:10:00,HOME,1\n"
    "T2,25:30:00,25:30:00,WORK,2\n"
    "T3,07:00:00,07:00:00,ELSEWHERE,1\n"
    "T3,07:00:00,07:00:00,ELSEWHERE,1\n"
    "T4,16:00:00,16:00:00,WORK,1\n"
    "T4,16:20:00,16:20:00,HOME,2\n"
)
TRIPS = (
    "route_id,service_id,trip_id,trip_headsign\n"
    "R1,WEEKDAYS,T1,City Centre\n"
    "R1,NIGHTS,T2,City Centre\n"
    "R1,UNUSED,T3,Somewhere Else\n"
    "R1,UNUSED,T3,Somewhere Else\n"
    "R1,WEEKDAYS,T4,Heading Home\n"
)
ROUTES = "route_id,route_short_name\nR1,39A\n"
CALENDAR = (
    "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
    "start_date,end_date\n"
    "WEEKDAYS,1,1,1,1,1,0,0,20261201,20270131\n"
    "NIGHTS,0,0,0,0,0,1,1,20261201,20270131\n"
    "UNUSED,1,1,1,1,1,1,1,20261201,20270131\n"
)
CALENDAR_DATES = (
    "service_id,date,exception_type\n"
    "WEEKDAYS,20261225,2\n"
    "NIGHTS,20261225,1\n"
    "UNUSED,20261225,1\n"
)
FILES = {
    "stops.txt": STOPS,
    "stop_times.txt": STOP_TIMES,
    "trips.txt": TRIPS,
    "routes.txt": ROUTES,
    "calendar.txt": CALENDAR,
    "calendar_dates.txt": CALENDAR_DATES,
}
OUR_STOPS = {"HOME", "WORK"}


@pytest.fixture
def feed(tmp_path):
    path = tmp_path / "feed.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in FILES.items():
            archive.writestr(name, content)
    return path


@pytest.fixture
def loaded(conn, feed):
    load_feeds(conn, [feed], OUR_STOPS)
    return conn


@pytest.mark.parametrize(
    "day, expected",
    [
        pytest.param(date(2026, 12, 14), {"feed:WEEKDAYS"}, id="monday"),
        pytest.param(date(2026, 12, 19), {"feed:NIGHTS"}, id="saturday"),
        pytest.param(date(2026, 12, 1), {"feed:WEEKDAYS"}, id="first-day-included"),
        pytest.param(date(2027, 1, 31), {"feed:NIGHTS"}, id="last-day-included"),
        pytest.param(date(2027, 2, 1), set(), id="after-calendar-ends"),
        pytest.param(date(2026, 12, 25), {"feed:NIGHTS"}, id="christmas-exceptions"),
    ],
)
def test_services_on(loaded, day, expected):
    assert services_on(loaded, day) == expected


@pytest.mark.parametrize(
    "value, seconds",
    [
        pytest.param("06:30:00", 6 * 3600 + 30 * 60, id="morning"),
        pytest.param("6:30:00", 6 * 3600 + 30 * 60, id="single-digit-hour"),
        pytest.param("25:10:00", 25 * 3600 + 10 * 60, id="after-midnight"),
    ],
)
def test_parse_time(value, seconds):
    assert parse_time(value) == seconds


def test_parse_date():
    assert parse_date("20261225") == "2026-12-25"


def test_only_our_stops_are_kept(loaded):
    rows = loaded.execute(
        "SELECT trip_id, stop_id, departure FROM gtfs_stop_times ORDER BY trip_id, stop_sequence"
    ).fetchall()

    assert rows == [
        ("feed:T1", "HOME", 6 * 3600 + 30 * 60),
        ("feed:T1", "WORK", 6 * 3600 + 52 * 60),
        ("feed:T2", "HOME", 25 * 3600 + 10 * 60),
        ("feed:T2", "WORK", 25 * 3600 + 30 * 60),
        ("feed:T4", "WORK", 16 * 3600),
        ("feed:T4", "HOME", 16 * 3600 + 20 * 60),
    ]


def test_trips_that_miss_our_stops_are_skipped(loaded):
    trips = loaded.execute(
        "SELECT trip_id, service_id, route, headsign FROM gtfs_trips ORDER BY trip_id"
    ).fetchall()

    assert trips == [
        ("feed:T1", "feed:WEEKDAYS", "39A", "City Centre"),
        ("feed:T2", "feed:NIGHTS", "39A", "City Centre"),
        ("feed:T4", "feed:WEEKDAYS", "39A", "Heading Home"),
    ]


def test_calendars_of_skipped_trips_are_skipped(loaded):
    calendar = loaded.execute(
        "SELECT service_id, days, start_date, end_date FROM gtfs_calendar ORDER BY service_id"
    ).fetchall()
    exceptions = loaded.execute(
        "SELECT service_id, date, exception_type FROM gtfs_calendar_dates ORDER BY service_id"
    ).fetchall()

    assert calendar == [
        ("feed:NIGHTS", "0000011", "2026-12-01", "2027-01-31"),
        ("feed:WEEKDAYS", "1111100", "2026-12-01", "2027-01-31"),
    ]
    assert exceptions == [
        ("feed:NIGHTS", "2026-12-25", 1),
        ("feed:WEEKDAYS", "2026-12-25", 2),
    ]


def test_reloading_replaces_instead_of_duplicating(loaded, feed):
    load_feeds(loaded, [feed], OUR_STOPS)

    (count,) = loaded.execute("SELECT COUNT(*) FROM gtfs_stop_times").fetchone()
    assert count == 6


def test_rows_are_keyed_by_header(feed):
    first = next(read_table(feed, "stops"))
    assert first["stop_id"] == "TEST0001"


def test_quoted_commas_stay_in_one_field(feed):
    names = [row["stop_name"] for row in read_table(feed, "stops")]
    assert "Bridge Road, Northside" in names


def test_stop_code_must_match_exactly(feed):
    stops = find_stops(feed, "101")
    assert [stop.id for stop in stops] == ["TEST0001"]


def test_name_search_ignores_case(feed):
    stops = find_stops(feed, "main street")
    assert {stop.id for stop in stops} == {"TEST0001", "TEST0002"}


def test_stops_without_code_are_found_by_name(feed):
    stops = find_stops(feed, "harbour")
    assert [stop.code for stop in stops] == [""]


@pytest.mark.parametrize(
    "day, value, expected",
    [
        pytest.param(
            date(2026, 12, 14),
            "06:30:00",
            datetime(2026, 12, 14, 6, 30),
            id="normal-day",
        ),
        pytest.param(
            date(2026, 12, 14),
            "25:10:00",
            datetime(2026, 12, 15, 1, 10),
            id="after-midnight",
        ),
        pytest.param(
            date(2027, 3, 28),
            "06:00:00",
            datetime(2027, 3, 28, 6, 0),
            id="clocks-forward",
        ),
        pytest.param(
            date(2027, 10, 31),
            "06:00:00",
            datetime(2027, 10, 31, 6, 0),
            id="clocks-back",
        ),
        pytest.param(
            date(2027, 3, 28),
            "00:30:00",
            datetime(2027, 3, 27, 23, 30),
            id="clocks-forward-before-change",
        ),
    ],
)
def test_service_time(day, value, expected):
    assert service_time(day, parse_time(value)) == expected.replace(tzinfo=DUBLIN)


def test_departures_on_a_weekday(loaded):
    assert departures(loaded, "HOME", "WORK", date(2026, 12, 14)) == [
        Departure(
            route="39A",
            headsign="City Centre",
            departs=datetime(2026, 12, 14, 6, 30, tzinfo=DUBLIN),
            arrives=datetime(2026, 12, 14, 6, 52, tzinfo=DUBLIN),
        )
    ]


def test_direction_matters(loaded):
    trips = departures(loaded, "WORK", "HOME", date(2026, 12, 14))
    assert [trip.headsign for trip in trips] == ["Heading Home"]


def test_late_trips_run_into_the_next_morning(loaded):
    (trip,) = departures(loaded, "HOME", "WORK", date(2026, 12, 19))
    assert trip.departs == datetime(2026, 12, 20, 1, 10, tzinfo=DUBLIN)


def test_no_departures_when_nothing_runs(loaded):
    assert departures(loaded, "HOME", "WORK", date(2027, 2, 1)) == []
