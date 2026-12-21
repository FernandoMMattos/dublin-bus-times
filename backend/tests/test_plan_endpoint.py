from dataclasses import replace
from datetime import date, datetime, time

import httpx
import pytest
from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor

from app.live import LiveFeed
from app.main import alarm_shortcut, alert, app, get_live, replan
from app.notify import new_topic
from app.profiles import DUBLIN, Journey, Profile, Shift, ShiftTimes, save_profile
from app.watch import Watch, load_watches

PROFILE = Profile(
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
def planner(client, key, loaded):
    """Saves the week like the web app and asks for plans like the Shortcut."""
    save_profile(loaded, "me", PROFILE)
    app.dependency_overrides[get_live] = lambda: LiveFeed(FeedMessage)
    client.headers["Authorization"] = f"Bearer {key}"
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


def test_the_key_alone_gets_a_plan(planner, shortcut):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})

    response = get_plan(shortcut, "morning")

    assert response.status_code == 200
    assert response.json()["leave_at"] == "06:25:00"


def test_plan_needs_the_key_not_a_session(client):
    response = get_plan(client, "morning")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_missing_profile_is_a_404(shortcut):
    response = get_plan(shortcut, "morning")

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


# The watcher's helpers in main.py
MORNING_ALARM = Watch(
    "me",
    date(2026, 12, 14),
    Shift.MORNING,
    datetime(2026, 12, 14, 6, 25, tzinfo=DUBLIN),
)


def test_replan_uses_the_saved_profile(loaded, monkeypatch):
    monkeypatch.setattr("app.main.get_live", lambda: None)
    save_profile(loaded, "me", PROFILE)

    best = replan(loaded, MORNING_ALARM)

    assert f"{best.leave_at:%H:%M}" == "06:25"


def test_replan_without_a_profile_fails_loudly(conn):
    with pytest.raises(LookupError):
        replan(conn, MORNING_ALARM)


def test_alarm_shortcut_runs_the_shortcut_for_that_shift(conn):
    shortcuts = {Shift.MORNING: "Bus alarm (morning)"}
    save_profile(conn, "me", PROFILE.model_copy(update={"shortcuts": shortcuts}))

    link = alarm_shortcut(conn, MORNING_ALARM)

    assert link == "shortcuts://run-shortcut?name=Bus%20alarm%20%28morning%29"


def test_alarm_shortcut_is_none_if_the_profile_names_none(conn):
    save_profile(conn, "me", PROFILE)
    assert alarm_shortcut(conn, MORNING_ALARM) is None


def alert_urls(conn, watch: Watch) -> list[str]:
    """Send a warning about this alarm and return where each one went."""
    urls = []

    def ntfy(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(ntfy)) as client:
        alert(conn, client, watch, "Leave now", "Take the 39A", None)
    return urls


def test_alert_goes_to_the_owners_topic(conn):
    new_topic(conn, "me")
    theirs = new_topic(conn, "friend")
    friends_alarm = replace(MORNING_ALARM, user_id="friend")

    assert alert_urls(conn, friends_alarm) == [f"https://ntfy.sh/{theirs}"]


def test_alert_without_a_topic_sends_nothing(conn):
    assert alert_urls(conn, MORNING_ALARM) == []
