from datetime import date

from app.schedule import DayPlan, get_days, save_days

MONDAY = date(2026, 12, 14)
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
