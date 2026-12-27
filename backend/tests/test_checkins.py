from datetime import date, datetime

import pytest

from app.checkins import Checkin, check_in, check_runs, load_checkins
from app.gtfs import Departure
from app.planner import Plan
from app.profiles import DUBLIN

SUNDAY = date(2026, 12, 13)
MONDAY = date(2026, 12, 14)


def at(hhmm: str) -> datetime:
    hours, minutes = hhmm.split(":")
    return datetime(2026, 12, 14, int(hours), int(minutes), tzinfo=DUBLIN)


# Leave at 06:25 for the 39A at 06:30, so the warning can come from 05:55.
PLAN = Plan(
    journey="Bus",
    leave_at=at("06:25"),
    departure=Departure(
        trip_id="T1",
        board_seq=1,
        alight_seq=2,
        route="39A",
        headsign="Example Road",
        departs=at("06:30"),
        arrives=at("06:50"),
    ),
)

WARNING = (
    "me",
    "Your bus alarm isn't set",
    (
        "Your phone didn't ask for today's plan. "
        "Leave at 06:25 for the 39A at 06:30. Tap to set the alarm."
    ),
)


@pytest.fixture
def check(conn):
    """Check the phones once at this time and return the warnings sent."""

    def run(now: str, plans: dict[str, Plan | None] | None = None) -> list[tuple]:
        plans = {"me": PLAN} if plans is None else plans
        sent = []
        check_runs(
            conn,
            at(now),
            plan_today=lambda user_id: plans[user_id],
            notify=lambda *warning: sent.append(warning),
        )
        return sent

    return run


def test_check_in_remembers_the_last_day(conn):
    check_in(conn, "me", SUNDAY)
    check_in(conn, "me", MONDAY)

    assert load_checkins(conn) == [Checkin("me", MONDAY, None)]


def test_warns_30_minutes_before_leaving(conn, check):
    check_in(conn, "me", SUNDAY)

    assert check("05:55") == [WARNING]
    assert load_checkins(conn) == [Checkin("me", SUNDAY, MONDAY)]


@pytest.mark.parametrize("now", ["05:30", "05:54", "06:25", "08:00"])
def test_no_warning_outside_the_last_30_minutes(conn, check, now):
    check_in(conn, "me", SUNDAY)

    assert check(now) == []


def test_no_warning_once_the_phone_asked_today(conn, check):
    check_in(conn, "me", MONDAY)

    assert check("06:00") == []


def test_warns_only_once_a_day(conn, check):
    check_in(conn, "me", SUNDAY)
    check("05:55")

    assert check("05:56") == []


def test_a_warning_yesterday_doesnt_stop_one_today(conn, check):
    check_in(conn, "me", date(2026, 12, 12))
    with conn:
        conn.execute("UPDATE checkins SET warned_on = ?", (SUNDAY.isoformat(),))

    assert check("05:55") == [WARNING]


def test_no_warning_without_a_shift(conn, check):
    check_in(conn, "me", SUNDAY)

    assert check("05:55", {"me": None}) == []


def test_phones_that_never_asked_are_left_alone(check):
    # "me" has a shift but has never set up the Shortcut.
    assert check("05:55") == []


def test_a_failed_plan_doesnt_stop_the_others(conn):
    check_in(conn, "broken", SUNDAY)
    check_in(conn, "me", SUNDAY)
    sent = []

    def plan_today(user_id: str) -> Plan:
        if user_id == "broken":
            raise LookupError("no profile")
        return PLAN

    check_runs(
        conn,
        at("05:55"),
        plan_today=plan_today,
        notify=lambda *warning: sent.append(warning),
    )

    assert sent == [WARNING]
