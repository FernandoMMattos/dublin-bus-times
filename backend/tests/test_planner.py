from datetime import datetime, time

from app.live import LiveTrip
from app.planner import alarm_time, plan
from app.profiles import DUBLIN, Journey


def journey(
    label="Bus",
    board="HOME",
    alight="WORK",
    to_stop=5,
    from_stop=3,
    buffer=0,
    live=True,
):
    return Journey(
        label=label,
        board=board,
        alight=alight,
        minutes_to_stop=to_stop,
        minutes_from_stop=from_stop,
        buffer_minutes=buffer,
        live=live,
    )


def monday(hour, minute=0):
    return datetime(2026, 12, 14, hour, minute, tzinfo=DUBLIN)


def test_leave_in_time_for_the_last_trip_that_gets_ypu_there(loaded):
    result = plan(loaded, [journey()], start=monday(7))

    assert result is not None
    assert result.departure.departs == monday(6, 30)
    assert result.leave_at == monday(6, 25)


def test_arriving_exatcly_on_time_counts(loaded):
    result = plan(loaded, [journey()], start=monday(6, 55))
    assert result is not None
    assert result.departure.arrives == monday(6, 52)


def test_late_trips_from_the_day_before_count(loaded):
    result = plan(loaded, [journey()], start=monday(2))

    assert result is not None
    assert result.departure.departs == monday(1, 10)
    assert result.leave_at == monday(1, 5)


def test_trips_hours_before_the_shift_dont_count(loaded):
    assert plan(loaded, [journey()], start=monday(6, 54)) is None


def test_picks_the_journey_that_lets_you_leave_latest(loaded):
    journeys = [
        journey("Far", to_stop=15),
        journey("Wrong way", board="WORK", alight="HOME"),
        journey("Near", to_stop=5),
    ]

    result = plan(loaded, journeys, start=monday(7))

    assert result is not None
    assert result.journey == "Near"


def test_alarm_time_rounds_down_to_the_minute():
    assert alarm_time(monday(6, 38).replace(second=30)) == time(6, 38)


def test_buffer_mover_the_deadline_earlier(loaded):
    assert plan(loaded, [journey(buffer=5)], start=monday(7)) is not None
    assert plan(loaded, [journey(buffer=6)], start=monday(7)) is None


def running(*delays):
    return {"T1": LiveTrip(cancelled=False, delays=delays)}


def test_cancelled_trips_are_skipped(loaded):
    live = {"T1": LiveTrip(cancelled=True, delays=())}
    assert plan(loaded, [journey()], start=monday(7), live=live) is None


def test_a_late_bus_can_make_you_late(loaded):
    live = running((1, 6 * 60))
    assert plan(loaded, [journey()], start=monday(7), live=live) is None


def test_a_late_bus_let_you_sleep_longer(loaded):
    result = plan(loaded, [journey()], start=monday(7), live=running((1, 2 * 60)))

    assert result is not None
    assert result.leave_at == monday(6, 25)
    assert result.departure.arrives == monday(6, 54)


def test_an_early_bus_means_leaving_earlier(loaded):
    result = plan(loaded, [journey()], start=monday(7), live=running((1, -2 * 60)))

    assert result is not None
    assert result.leave_at == monday(6, 23)
    assert result.departure.arrives == monday(6, 52)


def test_journeys_without_live_data_use_the_timetable(loaded):
    live = {"T1": LiveTrip(cancelled=True, delays=())}
    result = plan(loaded, [journey(live=False)], start=monday(7), live=live)

    assert result is not None
    assert result.leave_at == monday(6, 25)
