from datetime import time

import httpx
import pytest
from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor

from app.live import LiveFeed
from app.main import app, current_profile, get_live
from app.profiles import Journey, Profile, Shift, ShiftTimes
from app.watch import load_watches

PROFILE = Profile(
    name="me",
    shifts={
        Shift.MORNING: ShiftTimes(default=time(7)),
        Shift.EVENING: ShiftTimes(default=time(14)),
    },
    journeys=[
        Journey(
            label="Bus",
            board="HOME",
            alight="WORK",
            minutes_to_stop=5,
            minutes_from_stop=3,
        )
    ],
)
MONDAY = "2026-12-14"


@pytest.fixture
def planner(client, loaded):
    app.dependency_overrides[current_profile] = lambda: PROFILE
    app.dependency_overrides[get_live] = lambda: LiveFeed(FeedMessage)
    return client


def get_plan(client, slot, day=MONDAY):
    return client.get("/plan", params={"slot": slot, "day": day})


def test_morning_shift_gets_and_alarm(planner):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})

    response = get_plan(planner, "morning")

    assert response.status_code == 200
    body = response.json()
    assert body["leave_at"] == "06:25:00"
    assert body["message"] == "Leave at 06:25 for the 39A at 06:30 (Bus)"
    assert body["trip"]["route"] == "39A"


@pytest.mark.parametrize("scheduled", ["off", "evening"])
def test_no_alarm_unless_working_that_shift(planner, scheduled):
    planner.put("/schedule", json={"days": {MONDAY: scheduled}})

    body = get_plan(planner, "morning").json()

    assert body["leave_at"] is None
    assert body["message"] == "No morning shift on Mon 14 Dec"


def test_no_alarm_for_days_not_in_the_schedule(planner):
    assert get_plan(planner, "morning").json()["leave_at"] is None


def test_says_so_when_no_trip_gets_you_there(planner):
    planner.put("/schedule", json={"days": {MONDAY: "evening"}})

    body = get_plan(planner, "evening").json()

    assert body["leave_at"] is None
    assert body["message"] == "No trip gets you to work by 14:00"


def test_unknown_slot_is_rejected(planner):
    assert get_plan(planner, "lunch").status_code == 422


def test_plan_needs_a_token(anon_client):
    assert get_plan(anon_client, "morning").status_code == 401


def test_missing_profile_is_a_404(client, monkeypatch, tmp_path):
    monkeypatch.setattr("app.main.PROFILES_DIR", tmp_path)

    response = get_plan(client, "morning")

    assert response.status_code == 404
    assert response.json() == {"detail": "no profile for me"}


def cancelled(trip_id):
    feed = FeedMessage()
    trip = feed.entity.add(id="1").trip_update.trip
    trip.trip_id = trip_id
    trip.schedule_relationship = TripDescriptor.CANCELED
    return feed


def broken_feed():
    raise httpx.ConnectError("no network")


def test_cancelled_trip_is_not_planned(planner):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})
    app.dependency_overrides[get_live] = lambda: LiveFeed(lambda: cancelled("T1"))

    body = get_plan(planner, "morning").json()

    assert body["leave_at"] is None
    assert body["message"] == "No trip gets you to work by 07:00"


@pytest.mark.parametrize(
    "live",
    [
        pytest.param(lambda: None, id="no-api-key"),
        pytest.param(lambda: LiveFeed(broken_feed), id="feed-down"),
    ],
)
def test_falls_back_to_the_timetable(planner, live):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})
    app.dependency_overrides[get_live] = live

    body = get_plan(planner, "morning").json()

    assert body["leave_at"] == "06:25:00"
    assert body["message"] == (
        "Leave at 06:25 for the 39A at 06:30 (Bus)"
        " [timetable only: live data unavailable]"
    )


def test_watch_remembers_the_alarm(planner, conn):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})

    planner.get("/plan", params={"slot": "morning", "day": MONDAY, "watch": True})

    [watch] = load_watches(conn)
    assert (watch.day.isoformat(), watch.slot) == (MONDAY, "morning")
    assert f"{watch.alarm_at:%H:%M}" == "06:25"


def test_plan_without_watch_remembers_nothing(planner, conn):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})

    get_plan(planner, "morning")

    assert load_watches(conn) == []
