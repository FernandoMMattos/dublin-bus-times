import shutil
from datetime import date, datetime

import pytest

from app import gtfs
from app.gtfs import (
    Departure,
    NoTripsError,
    Service,
    Stop,
    departures,
    find_stops,
    get_stop,
    load_feeds,
    parse_date,
    parse_time,
    read_table,
    search_stops,
    service_time,
    services_on,
    unknown_stops,
    unloaded_stops,
)
from app.profiles import DUBLIN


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
    load_feeds(loaded, [feed], {"HOME", "WORK"})

    (count,) = loaded.execute("SELECT COUNT(*) FROM gtfs_stop_times").fetchone()
    assert count == 6


def test_feeds_are_read_before_the_database_is_locked(loaded, feed, monkeypatch):
    in_transaction = []
    real_read_table = gtfs.read_table

    def spy(feed, name):
        in_transaction.append(loaded.in_transaction)
        return real_read_table(feed, name)

    monkeypatch.setattr(gtfs, "read_table", spy)
    load_feeds(loaded, [feed], {"HOME", "WORK"})

    assert len(in_transaction) == 6  # one read per GTFS file
    assert not any(in_transaction)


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


def test_saved_stops_list_the_routes_you_can_board_there(loaded):
    [stop] = search_stops(loaded, "home park")
    assert stop.id == "HOME"
    assert stop.code == "301"
    assert stop.serves == (Service(route="39A", towards="City Centre"),)


def test_stops_where_you_can_only_get_off_are_still_saved(loaded):
    [stop] = search_stops(loaded, "park lane")
    assert stop.serves == ()


def test_every_served_stop_is_saved_not_only_ours(loaded):
    assert [stop.id for stop in search_stops(loaded, "far away")] == ["ELSEWHERE"]


def test_stops_that_no_trip_serves_are_left_out(loaded):
    assert search_stops(loaded, "main street") == []


def test_saved_stop_code_must_match_exactly(loaded):
    assert [stop.id for stop in search_stops(loaded, "303")] == ["WORK"]
    assert search_stops(loaded, "30") == []


def test_names_that_start_with_the_query_come_first(loaded):
    assert [stop.id for stop in search_stops(loaded, "PARK")] == ["MIDDLE", "HOME"]


def test_a_stop_in_two_feeds_is_saved_once(conn, feed):
    other = feed.with_name("other.zip")
    shutil.copy(feed, other)
    load_feeds(conn, [feed, other], {"HOME", "WORK"})

    [stop] = search_stops(conn, "home park")
    assert stop.serves == (Service(route="39A", towards="City Centre"),)


def test_reloading_forgets_stops_that_are_gone(loaded, feed):
    loaded.execute("INSERT INTO gtfs_stops VALUES ('OLD', '999', 'Closed Stop')")
    loaded.execute("INSERT INTO gtfs_stop_routes VALUES ('OLD', '1', 'Nowhere')")
    load_feeds(loaded, [feed], {"HOME", "WORK"})

    assert search_stops(loaded, "closed stop") == []
    (routes,) = loaded.execute(
        "SELECT COUNT(*) FROM gtfs_stop_routes WHERE stop_id = 'OLD'"
    ).fetchone()
    assert routes == 0


def test_search_returns_at_most_the_limit(loaded):
    assert len(search_stops(loaded, "a", limit=2)) == 2


def test_get_stop(loaded):
    assert get_stop(loaded, "HOME") == Stop(
        id="HOME",
        code="301",
        name="Home Park",
        serves=(Service(route="39A", towards="City Centre"),),
    )


def test_get_stop_that_isnt_in_any_feed(loaded):
    assert get_stop(loaded, "NOWHERE") is None


def test_unknown_stops(loaded):
    assert unknown_stops(loaded, {"HOME", "ELSEWHERE", "NOWHERE"}) == {"NOWHERE"}


def test_unloaded_stops_are_known_but_have_no_times_yet(loaded):
    assert unloaded_stops(loaded, {"HOME", "ELSEWHERE", "NOWHERE"}) == {"ELSEWHERE"}


def test_blank_search_finds_nothing(loaded):
    assert search_stops(loaded, "   ") == []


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
            trip_id="T1",
            board_seq=1,
            alight_seq=3,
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


def test_feed_without_our_stops_keeps_old_timetable(loaded, feed):
    with pytest.raises(NoTripsError):
        load_feeds(loaded, [feed], {"SOWHERE_ELSE"})

    (count,) = loaded.execute("SELECT COUNT(*) FROM gtfs_stop_times").fetchone()
    assert count == 6


def test_with_no_stops_yet_the_stop_search_is_still_loaded(conn, feed):
    counts = load_feeds(conn, [feed], set())

    assert counts == {feed.stem: 0}
    assert [stop.id for stop in search_stops(conn, "home park")] == ["HOME"]
