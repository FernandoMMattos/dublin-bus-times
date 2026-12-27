import threading
from dataclasses import replace
from datetime import date, datetime

import httpx
import pytest

from app.gtfs import Departure
from app.planner import Plan
from app.profiles import DUBLIN, Shift
from app.watch import Watch, check_watches, load_watches, save_watch, watch_forever

FRIDAY = date(2026, 12, 18)


def at(hhmm: str) -> datetime:
    hours, minutes = hhmm.split(":")
    return datetime(2026, 12, 18, int(hours), int(minutes), tzinfo=DUBLIN)


def bus(leave: str, departs: str) -> Plan:
    return Plan(
        journey="Bus",
        leave_at=at(leave),
        departure=Departure(
            trip_id="T1",
            board_seq=1,
            alight_seq=5,
            route="74",
            headsign="Eden Quay",
            departs=at(departs),
            arrives=at("06:55"),
        ),
    )


ALARM = Watch("me", FRIDAY, Shift.MORNING, at("06:36"))


@pytest.fixture
def check(conn):
    """Check the watches once, with this new plan, and return what was sent."""
    save_watch(conn, ALARM)

    def run(new_plan: Plan | None, now: str = "05:45") -> list[tuple[str, str]]:
        sent = []
        check_watches(
            conn,
            at(now),
            replan=lambda watch: new_plan,
            notify=lambda watch, title, message, click: sent.append((title, message)),
            shortcut=lambda watch: None,
        )
        return sent

    return run


def test_same_plan_sends_nothing(conn, check):
    assert check(bus("06:36", "06:44")) == []
    assert load_watches(conn) == [ALARM]


def test_earlier_plan_sends_a_warning(conn, check):
    sent = check(bus("06:25", "06:33"))

    assert sent == [
        ("Leave at 06:25", "Take the 74 at 06:33. Your alarm is set for 06:36.")
    ]
    assert load_watches(conn)[0].alarm_at == at("06:25")


def test_the_same_change_is_only_sent_once(check):
    check(bus("06:25", "06:33"))
    assert check(bus("06:25", "06:33")) == []


def test_alarms_are_compared_by_the_minute(check):
    # Leaving at 06:34:59 needs a 06:34 alarm, which is 2 minutes early.
    plan = replace(bus("06:36", "06:43"), leave_at=at("06:34").replace(second=59))
    assert check(plan)[0][0] == "Leave at 06:34"


def test_a_one_minute_change_is_not_worth_waking_for(check):
    assert check(bus("06:35", "06:43")) == []


def test_a_later_plan_keeps_the_safe_alarm(conn, check):
    assert check(bus("06:45", "06:53")) == []
    assert load_watches(conn) == [ALARM]


def test_leave_now_if_the_new_time_has_passed(check):
    sent = check(bus("06:20", "06:28"), now="06:20")
    assert sent[0][0] == "Leave now"


def test_no_trip_at_all_sends_a_warning_once(conn, check):
    [(title, message)] = check(None)

    assert title == "No bus gets you there in time"
    assert "06:36" in message
    assert load_watches(conn) == []


def test_stops_watching_once_the_alarm_rings(conn, check):
    assert check(bus("06:20", "06:28"), now="06:36") == []
    assert load_watches(conn) == []


def test_a_failed_replan_keeps_watching(conn):
    save_watch(conn, ALARM)

    def broken(watch):
        raise FileNotFoundError("no profile")

    check_watches(
        conn,
        at("05:45"),
        replan=broken,
        notify=lambda *args: None,
        shortcut=lambda watch: None,
    )

    assert load_watches(conn) == [ALARM]


def test_a_failed_send_is_tried_again_next_time(conn, check):
    def ntfy_down(watch, title, message, click):
        raise httpx.ConnectError("no network")

    with pytest.raises(httpx.ConnectError):
        check_watches(
            conn,
            at("05:45"),
            replan=lambda w: bus("06:25", "06:33"),
            notify=ntfy_down,
            shortcut=lambda watch: None,
        )

    assert len(check(bus("06:25", "06:33"))) == 1


def notifications(conn, new_plan: Plan | None) -> list[tuple[str, str, str | None]]:
    """Check once, with a Shortcut named after the shift, and return every field."""
    save_watch(conn, ALARM)
    sent = []
    check_watches(
        conn,
        at("05:45"),
        replan=lambda watch: new_plan,
        notify=lambda watch, *notification: sent.append(notification),
        shortcut=lambda watch: f"shortcuts://{watch.slot}",
    )
    return sent


def test_tapping_the_warning_runs_the_shortcut(conn):
    [(_, message, click)] = notifications(conn, bus("06:25", "06:33"))

    assert message.endswith("Your alarm is set for 06:36. Tap to move it.")
    assert click == "shortcuts://morning"


def test_no_trip_warning_does_not_run_the_shortcut(conn):
    # Running it would delete the alarm and find no trip to set a new one.
    [(_, message, click)] = notifications(conn, None)

    assert click is None
    assert "Tap" not in message


class StopAfter(threading.Event):
    """A stop event whose wait lets the loop run `rounds` times."""

    def __init__(self, rounds: int) -> None:
        super().__init__()
        self.rounds = rounds

    def wait(self, timeout: float | None = None) -> bool:
        self.rounds -= 1
        return self.rounds < 0


def test_watching_survives_a_failed_check(caplog):
    calls = []

    def check():
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("no network")

    watch_forever(StopAfter(rounds=2), check, every=0)

    assert len(calls) == 2
    assert "alarm check failed" in caplog.text


def test_the_warning_says_whose_alarm_it_is(conn):
    save_watch(conn, ALARM)
    owners = []

    check_watches(
        conn,
        at("05:45"),
        replan=lambda watch: bus("06:25", "06:33"),
        notify=lambda watch, *notification: owners.append(watch.user_id),
        shortcut=lambda watch: None,
    )

    assert owners == ["me"]
