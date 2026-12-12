import zipfile

import pytest

from app.gtfs import find_stops, read_table

STOPS = (
    "\ufeffstop_id,stop_code,stop_name,stop_lat,stop_lon\n"
    "TEST0001,101,Main Street,53.35,-6.26\n"
    "TEST0002,1010,Upper Main Street,53.36,-6.26\n"
    'TEST0003,202,"Bridge Road, Northside",53.34,-6.25\n'
    "LUAS0001,,Harbour Square,53.34,-6.24\n"
)


@pytest.fixture
def feed(tmp_path):
    path = tmp_path / "feed.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("stops.txt", STOPS)
    return path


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
