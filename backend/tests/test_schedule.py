from datetime import date, time

import pytest

from app.schedule import (
    DayPlan,
    get_days,
    get_email_days,
    plan_for,
    save_days,
    save_email_days,
)

MONDAY = date(2026, 12, 14)
TUESDAY = date(2026, 12, 15)
WEDNESDAY = date(2026, 12, 16)
SUNDAY = date(2026, 12, 20)


def test_saved_week_can_be_read_back(conn):
    week = {
        date(2026, 12, 14): DayPlan.MORNING,
        date(2026, 12, 15): DayPlan.OFF,
    }
    save_days(conn, "me", week)

    assert get_days(conn, "me", MONDAY, SUNDAY) == week


def test_saving_a_day_again_replaces_it(conn):
    save_days(conn, "me", {MONDAY: DayPlan.MORNING})
    save_days(conn, "me", {MONDAY: DayPlan.EVENING})

    assert get_days(conn, "me", MONDAY, MONDAY) == {MONDAY: DayPlan.EVENING}
    row_count = conn.execute("SELECT COUNT(*) FROM schedule").fetchone()[0]
    assert row_count == 1


def test_days_outside_range_are_excluded(conn):
    save_days(
        conn,
        "me",
        {
            date(2026, 12, 13): DayPlan.MORNING,  # day before start
            MONDAY: DayPlan.MORNING,
            SUNDAY: DayPlan.EVENING,
            date(2026, 12, 21): DayPlan.EVENING,  # day after end
        },
    )

    assert get_days(conn, "me", MONDAY, SUNDAY) == {
        MONDAY: DayPlan.MORNING,
        SUNDAY: DayPlan.EVENING,
    }


def test_other_users_days_are_not_returned(conn):
    save_days(conn, "someone-else", {MONDAY: DayPlan.MORNING})

    assert get_days(conn, "me", MONDAY, SUNDAY) == {}


def test_empty_schedule_returns_empty_dict(conn):
    assert get_days(conn, "me", MONDAY, SUNDAY) == {}


@pytest.mark.parametrize(
    ("start", "plan"),
    [
        (None, DayPlan.OFF),
        (time(7), DayPlan.MORNING),
        (time(13, 59), DayPlan.MORNING),
        (time(14), DayPlan.EVENING),
    ],
)
def test_a_start_time_says_which_shift_it_is(start, plan):
    assert plan_for(start) == plan


# What read_schedule_email gives for one week
EMAIL = {MONDAY: time(11), TUESDAY: time(14), WEDNESDAY: None}


def test_the_first_email_fills_the_week(conn):
    expected = {
        MONDAY: DayPlan.MORNING,
        TUESDAY: DayPlan.EVENING,
        WEDNESDAY: DayPlan.OFF,
    }

    assert save_email_days(conn, "me", EMAIL) == expected
    assert get_days(conn, "me", MONDAY, SUNDAY) == expected
    assert get_email_days(conn, "me", MONDAY, SUNDAY) == EMAIL


def test_the_same_email_again_keeps_changes_made_by_hand(conn):
    save_email_days(conn, "me", EMAIL)
    save_days(conn, "me", {TUESDAY: DayPlan.OFF})  # swapped with someone

    assert save_email_days(conn, "me", EMAIL) == {}
    assert get_days(conn, "me", TUESDAY, TUESDAY) == {TUESDAY: DayPlan.OFF}


def test_an_email_that_changes_a_day_replaces_that_day_only(conn):
    save_email_days(conn, "me", EMAIL)
    save_days(conn, "me", {TUESDAY: DayPlan.OFF, WEDNESDAY: DayPlan.MORNING})

    changed = save_email_days(conn, "me", EMAIL | {TUESDAY: time(16)})

    assert changed == {TUESDAY: DayPlan.EVENING}
    assert get_days(conn, "me", TUESDAY, WEDNESDAY) == {
        TUESDAY: DayPlan.EVENING,
        WEDNESDAY: DayPlan.MORNING,
    }
    # The next email is compared with this one.
    assert get_email_days(conn, "me", TUESDAY, TUESDAY) == {TUESDAY: time(16)}


def test_someone_elses_email_is_not_compared_with_yours(conn):
    save_email_days(conn, "friend", EMAIL)

    assert save_email_days(conn, "me", EMAIL) == {
        MONDAY: DayPlan.MORNING,
        TUESDAY: DayPlan.EVENING,
        WEDNESDAY: DayPlan.OFF,
    }
