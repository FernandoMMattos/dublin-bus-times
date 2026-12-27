from datetime import date, datetime, time

import httpx
import pytest
from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor

from app.auth import create_user
from app.checkins import Checkin, load_checkins
from app.live import LiveFeed
from app.main import (
    ALARM_SHORTCUT,
    alert,
    app,
    get_live,
    get_now,
    plan_today,
    replan,
    speaks,
)
from app.notify import new_topic
from app.profiles import DUBLIN, Journey, Profile, Shift, ShiftTimes, save_profile
from app.schedule import DayPlan, save_days, save_email_days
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


def it_is(hour: int, minute: int = 0) -> None:
    """Set the server's clock to this time on MONDAY."""
    now = datetime(2026, 12, 14, hour, minute, tzinfo=DUBLIN)
    app.dependency_overrides[get_now] = lambda: now


@pytest.fixture
def planner(client, key, loaded):
    """Saves the week like the web app and asks for plans like the Shortcut,
    at 05:30 on MONDAY, when the morning automation runs."""
    save_profile(loaded, "me", PROFILE)
    app.dependency_overrides[get_live] = lambda: LiveFeed(FeedMessage)
    it_is(5, 30)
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
    assert (
        body["message"]
        == "Morning shift at 07:00. Alarm at 06:25 for the 39A at 06:30 (Bus)"
    )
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


@pytest.mark.parametrize("shift", ["morning", "evening"])
def test_without_a_slot_it_plans_the_days_shift(planner, shift):
    planner.put("/schedule", json={"days": {MONDAY: shift}})

    body = planner.get("/plan", params={"day": MONDAY}).json()

    assert body["slot"] == shift


@pytest.mark.parametrize("week", [{MONDAY: "off"}, {}], ids=["off", "not-planned"])
def test_without_a_slot_on_a_day_off(planner, week):
    planner.put("/schedule", json={"days": week})

    body = planner.get("/plan", params={"day": MONDAY}).json()

    assert body["slot"] is None
    assert body["leave_at"] is None
    assert body["message"] == "No shift on Mon 14 Dec"


def test_without_a_day_it_plans_today(planner):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})

    body = planner.get("/plan").json()

    assert (body["day"], body["leave_at"]) == (MONDAY, "06:25:00")


def test_no_alarm_once_the_shift_has_started(planner):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})
    it_is(12, 30)

    body = planner.get("/plan", params={"watch": True}).json()

    assert body["leave_at"] is None
    assert body["message"] == "Your morning shift started at 07:00"


def test_the_emails_start_time_is_used(planner, conn):
    save_email_days(conn, "me", {date(2026, 12, 14): time(11)})
    it_is(12, 30)

    body = planner.get("/plan").json()

    assert body["message"] == "Your morning shift started at 11:00"


def test_a_day_changed_by_hand_uses_the_usual_time(planner, conn):
    save_email_days(conn, "me", {date(2026, 12, 14): time(11)})
    planner.put("/schedule", json={"days": {MONDAY: "evening"}})
    it_is(15)

    body = planner.get("/plan").json()

    assert body["message"] == "Your evening shift started at 14:00"


@pytest.mark.parametrize("minute", [25, 26])
def test_no_alarm_once_its_time_to_leave(planner, conn, minute):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})
    it_is(6, minute)

    body = planner.get("/plan", params={"watch": True}).json()

    assert body["leave_at"] is None
    assert body["message"] == (
        "Too late for an alarm: you had to leave at 06:25 for the 39A at 06:30 (Bus)"
    )
    assert load_watches(conn) == []


def test_an_alarm_a_minute_from_now(planner):
    planner.put("/schedule", json={"days": {MONDAY: "morning"}})
    it_is(6, 24)

    assert planner.get("/plan").json()["leave_at"] == "06:25:00"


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
        "Morning shift at 07:00. Alarm at 06:25 for the 39A at 06:30 (Bus)"
        " [timetable only: live data unavailable]"
    )


# One notification a day: the automation runs at 05:30 and 12:30, and only
# one of those runs speaks.


@pytest.mark.parametrize(
    ("working", "hour", "minute", "spoken"),
    [
        (DayPlan.MORNING, 5, 30, True),
        (DayPlan.MORNING, 12, 30, False),
        (DayPlan.OFF, 5, 30, True),
        (DayPlan.OFF, 12, 30, False),
        (DayPlan.EVENING, 5, 30, False),
        (DayPlan.EVENING, 12, 30, True),
        (DayPlan.OFF, 11, 59, True),
        (DayPlan.OFF, 12, 0, False),
    ],
)
def test_one_run_a_day_speaks(working, hour, minute, spoken):
    now = datetime(2026, 12, 14, hour, minute, tzinfo=DUBLIN)

    assert speaks(working, now) is spoken


@pytest.mark.parametrize(
    ("week", "hour", "quiet"),
    [
        ({MONDAY: "morning"}, 5, None),
        ({MONDAY: "morning"}, 12, True),
        ({MONDAY: "off"}, 5, None),
        ({MONDAY: "off"}, 12, True),
        ({}, 12, True),
        ({MONDAY: "evening"}, 5, True),
        ({MONDAY: "evening"}, 12, None),
    ],
)
def test_the_automation_hears_one_message_a_day(planner, week, hour, quiet):
    planner.put("/schedule", json={"days": week})
    it_is(hour, 30)

    body = planner.get("/plan").json()

    assert body["quiet"] is quiet
    assert body["message"]


def test_a_quiet_answer_still_sets_the_alarm(planner, loaded):
    # The test timetable only has morning trips, so this evening shift starts
    # at 07:00. The 05:30 run sets its alarm without a notification.
    shifts = {**PROFILE.shifts, Shift.EVENING: ShiftTimes(default=time(7))}
    save_profile(loaded, "me", PROFILE.model_copy(update={"shifts": shifts}))
    planner.put("/schedule", json={"days": {MONDAY: "evening"}})

    body = planner.get("/plan").json()

    assert body["quiet"] is True
    assert body["leave_at"] == "06:25:00"


def test_asking_for_a_slot_is_never_quiet(planner):
    planner.put("/schedule", json={"days": {MONDAY: "evening"}})

    body = get_plan(planner, "evening").json()

    assert body["quiet"] is None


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

    assert best is not None
    assert f"{best.leave_at:%H:%M}" == "06:25"


def test_replan_uses_the_emails_start_time(loaded, monkeypatch):
    monkeypatch.setattr("app.main.get_live", lambda: None)
    save_profile(loaded, "me", PROFILE)
    # The only bus that morning gets you to work at 06:55: in time for 07:00,
    # the usual start, but not for 06:50.
    save_email_days(loaded, "me", {date(2026, 12, 14): time(6, 50)})

    best = replan(loaded, MORNING_ALARM)

    assert best is None


def test_replan_without_a_profile_fails_loudly(conn):
    with pytest.raises(LookupError):
        replan(conn, MORNING_ALARM)


def test_tapping_a_warning_runs_the_shared_shortcut():
    assert ALARM_SHORTCUT == "shortcuts://run-shortcut?name=Bus%20alarm"


def alert_urls(conn, user_id: str) -> list[str]:
    """Send this person a warning and return where each one went."""
    urls = []

    def ntfy(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(ntfy)) as client:
        alert(conn, client, user_id, "Leave now", "Take the 39A", None)
    return urls


def test_alert_goes_to_the_owners_topic(conn):
    new_topic(conn, "me")
    theirs = new_topic(conn, "friend")

    assert alert_urls(conn, "friend") == [f"https://ntfy.sh/{theirs}"]


def test_alert_without_a_topic_sends_nothing(conn):
    assert alert_urls(conn, "me") == []


# Checking that the phone's automation ran


def test_asking_for_a_plan_checks_the_phone_in(planner, conn):
    planner.get("/plan")

    assert load_checkins(conn) == [Checkin("me", date(2026, 12, 14), None)]


def test_a_failed_plan_doesnt_check_in(client, key, conn):
    # No profile yet, so the Shortcut gets a 404 and sets no alarm.
    client.headers["Authorization"] = f"Bearer {key}"

    assert client.get("/plan").status_code == 404
    assert load_checkins(conn) == []


@pytest.mark.parametrize(
    ("week", "leave"),
    [
        ({date(2026, 12, 14): DayPlan.MORNING}, "06:25"),
        ({date(2026, 12, 14): DayPlan.OFF}, None),
        ({}, None),
    ],
)
def test_plan_today_follows_the_week(loaded, week, leave):
    save_profile(loaded, "me", PROFILE)
    save_days(loaded, "me", week)

    best = plan_today(loaded, "me", datetime(2026, 12, 14, 5, 0, tzinfo=DUBLIN))

    assert (f"{best.leave_at:%H:%M}" if best else None) == leave


def test_plan_today_without_a_profile_is_none(loaded):
    save_days(loaded, "me", {date(2026, 12, 14): DayPlan.MORNING})

    assert plan_today(loaded, "me", datetime(2026, 12, 14, 5, tzinfo=DUBLIN)) is None


# The Week tab's preview

WEEK = {"start": MONDAY, "end": "2026-12-20"}


@pytest.fixture
def week_tab(client, loaded):
    """The web app, signed in as "me", with trips saved."""
    save_profile(loaded, "me", PROFILE)
    return client


def test_the_preview_shows_each_working_day(week_tab):
    week = {MONDAY: "morning", "2026-12-15": "off", "2026-12-16": "evening"}
    week_tab.put("/schedule", json={"days": week})

    response = week_tab.get("/plans", params=WEEK)

    assert response.status_code == 200
    monday, wednesday = response.json()
    assert monday["day"] == MONDAY
    assert (monday["slot"], monday["start"]) == ("morning", "07:00:00")
    assert monday["leave_at"] == "06:25:00"
    assert monday["trip"]["route"] == "39A"
    # The test timetable has no trip that gets you in for 14:00.
    assert wednesday["day"] == "2026-12-16"
    assert (wednesday["slot"], wednesday["start"]) == ("evening", "14:00:00")
    assert (wednesday["leave_at"], wednesday["trip"]) == (None, None)


def test_the_preview_uses_the_emails_start_time(week_tab, loaded):
    week_tab.put("/schedule", json={"days": {MONDAY: "morning"}})
    # The 06:30 bus gets in at 06:52 plus a 3-minute walk: too late for 06:50.
    save_email_days(loaded, "me", {date(2026, 12, 14): time(6, 50)})

    [monday] = week_tab.get("/plans", params=WEEK).json()

    assert (monday["start"], monday["leave_at"]) == ("06:50:00", None)


def test_the_preview_without_trips_is_empty(client):
    client.put("/schedule", json={"days": {MONDAY: "morning"}})

    assert client.get("/plans", params=WEEK).json() == []


def test_the_preview_is_only_your_own(week_tab, sign_in, conn):
    week_tab.put("/schedule", json={"days": {MONDAY: "morning"}})
    create_user(conn, "friend")
    save_profile(conn, "friend", PROFILE)
    friend = sign_in("friend")
    friend.put("/schedule", json={"days": {"2026-12-15": "morning"}})

    previews = friend.get("/plans", params=WEEK).json()

    assert [preview["day"] for preview in previews] == ["2026-12-15"]


@pytest.mark.parametrize(
    ("end", "status"),
    [("2026-12-13", 400), ("2026-12-27", 200), ("2026-12-28", 400)],
)
def test_the_preview_covers_up_to_14_days(week_tab, end, status):
    response = week_tab.get("/plans", params={"start": MONDAY, "end": end})

    assert response.status_code == status
