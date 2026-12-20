import sqlite3
import zipfile
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user
from app.db import get_db, init_db
from app.deps import SESSION_COOKIE
from app.gtfs import load_feeds
from app.main import app
from app.sessions import create_session


@pytest.fixture
def conn():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    init_db(conn)
    yield conn
    conn.close()


@pytest.fixture
def test_db(conn):
    """Point the app at the in-memory test database."""
    app.dependency_overrides[get_db] = lambda: conn
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def anon_client(test_db):
    return TestClient(app)


@pytest.fixture
def sign_in(test_db, conn):
    """Makes browsers that are signed in to the web app, with a session cookie."""

    def sign_in(user_id: str) -> TestClient:
        browser = TestClient(app)
        browser.cookies.set(
            SESSION_COOKIE, create_session(conn, user_id, datetime.now(UTC))
        )
        return browser

    return sign_in


@pytest.fixture
def key(conn):
    """Makes the user "me" and returns their Shortcut key."""
    return create_user(conn, "me")


@pytest.fixture
def client(sign_in, key):
    """The web app, signed in as "me"."""
    return sign_in("me")


@pytest.fixture
def shortcut(test_db, key):
    """The alarm Shortcut on "me"'s phone: it has the key and no session."""
    return TestClient(app, headers={"Authorization": f"Bearer {key}"})


STOPS = (
    "\ufeffstop_id,stop_code,stop_name,stop_lat,stop_lon\n"
    "TEST0001,101,Main Street,53.35,-6.26\n"
    "TEST0002,1010,Upper Main Street,53.36,-6.26\n"
    'TEST0003,202,"Bridge Road, Northside",53.34,-6.25\n'
    "LUAS0001,,Harbour Square,53.34,-6.24\n"
    "HOME,301,Home Park,53.33,-6.27\n"
    "MIDDLE,302,Park Lane,53.34,-6.27\n"
    "WORK,303,Work Quay,53.35,-6.25\n"
    "ELSEWHERE,304,Far Away,53.30,-6.30\n"
)

STOP_TIMES = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type\n"
    "T1,06:30:00,06:30:00,HOME,1,0\n"
    "T1,06:40:00,06:40:00,MIDDLE,2,1\n"
    "T1,06:52:00,06:52:00,WORK,3,1\n"
    "T2,25:10:00,25:10:00,HOME,1,0\n"
    "T2,25:30:00,25:30:00,WORK,2,1\n"
    "T3,07:00:00,07:00:00,ELSEWHERE,1,0\n"
    "T3,07:00:00,07:00:00,ELSEWHERE,1,0\n"
    "T4,16:00:00,16:00:00,WORK,1,0\n"
    "T4,16:20:00,16:20:00,HOME,2,1\n"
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
