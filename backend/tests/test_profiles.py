import json
from datetime import date, time, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.profiles import (
    Journey,
    Profile,
    Shift,
    all_stop_ids,
    get_profile,
    load_profile,
    save_profile,
)

EXAMPLE_PROFILE = Path(__file__).parent.parent / "profiles" / "example.yaml"

JOURNEYS = [
    {
        "label": "Bus",
        "board": "HOME",
        "alight": "WORK",
        "minutes_to_stop": 5,
        "minutes_from_stop": 3,
    }
]


@pytest.fixture
def profile() -> Profile:
    return Profile.model_validate(
        {
            "shifts": {
                "morning": {"default": "07:00", "overrides": {"sunday": "08:00"}},
                "evening": {"default": "14:00"},
            },
            "journeys": JOURNEYS,
        }
    )


@pytest.mark.parametrize(
    "shift, day, expected",
    [
        pytest.param(
            Shift.MORNING, date(2026, 12, 14), time(7, 0), id="morning-weekday"
        ),
        pytest.param(
            Shift.MORNING, date(2026, 12, 12), time(7, 0), id="morning-saturday"
        ),
        pytest.param(
            Shift.MORNING, date(2026, 12, 13), time(8, 0), id="morning-sunday"
        ),
        pytest.param(
            Shift.EVENING, date(2026, 12, 15), time(14, 0), id="evening-weekday"
        ),
        pytest.param(
            Shift.EVENING, date(2026, 12, 13), time(14, 0), id="evening-sunday"
        ),
    ],
)
def test_shift_start_time(profile, shift, day, expected):
    assert profile.shifts[shift].start_on(day).time() == expected


@pytest.mark.parametrize(
    "day, expected_offset",
    [
        pytest.param(date(2026, 12, 13), timedelta(hours=0), id="winter"),
        pytest.param(date(2027, 3, 28), timedelta(hours=1), id="clocks-go-forward-day"),
        pytest.param(date(2027, 6, 14), timedelta(hours=1), id="summer"),
    ],
)
def test_shift_start_uses_dublin_offset(profile, day, expected_offset):
    start = profile.shifts[Shift.MORNING].start_on(day)
    assert start.utcoffset() == expected_offset


def test_misspelled_weekday_is_rejected():
    with pytest.raises(ValidationError):
        Profile.model_validate(
            {
                "shifts": {
                    "morning": {"default": "07:00", "overrides": {"sundy": "08:00"}},
                    "evening": {"default": "14:00"},
                },
                "journeys": JOURNEYS,
            }
        )


def test_example_profile_file_loads_with_correct_times():
    profile = load_profile(EXAMPLE_PROFILE)

    morning = profile.shifts[Shift.MORNING]
    assert morning.default == time(7, 0)
    assert morning.start_on(date(2026, 12, 13)).time() == time(8, 0)  # Sunday
    assert profile.shifts[Shift.EVENING].default == time(14, 0)


def test_profile_needs_at_least_one_journey():
    with pytest.raises(ValidationError):
        Profile.model_validate({"shifts": {}, "journeys": []})


def test_stop_ids_lists_each_stop_once(profile):
    bus = JOURNEYS[0]
    luas = {**bus, "label": "Luas", "board": "HOME", "alight": "LUAS_WORK"}
    profile = profile.model_copy(
        update={"journeys": [*profile.journeys, Journey(**luas)]}
    )

    assert profile.stop_ids() == {"HOME", "WORK", "LUAS_WORK"}


def test_shortcuts_are_optional(profile):
    assert profile.shortcuts == {}


def test_shortcuts_are_named_per_shift(profile):
    data = {**profile.model_dump(), "shortcuts": {"morning": "Bus alarm (morning)"}}

    assert Profile.model_validate(data).shortcuts == {
        Shift.MORNING: "Bus alarm (morning)"
    }


def test_profile_needs_times_for_every_shift():
    with pytest.raises(ValidationError, match="missing times for: evening"):
        Profile.model_validate(
            {
                "shifts": {"morning": {"default": "07:00"}},
                "journeys": JOURNEYS,
            }
        )


def test_walks_over_two_hours_are_rejected():
    with pytest.raises(ValidationError):
        Journey(**{**JOURNEYS[0], "minutes_to_stop": 121})


def test_at_most_ten_journeys(profile):
    with pytest.raises(ValidationError):
        Profile.model_validate({**profile.model_dump(), "journeys": JOURNEYS * 11})


def test_saved_profile_comes_back_the_same(conn, profile):
    save_profile(conn, "me", profile)
    assert get_profile(conn, "me") == profile


def test_a_profile_saved_with_a_name_still_loads(conn, profile):
    """Profiles saved before the name was dropped still have one in their JSON."""
    old = {**profile.model_dump(mode="json"), "name": "me"}
    with conn:
        conn.execute(
            "INSERT INTO profiles (user_id, profile) VALUES (?, ?)",
            ("me", json.dumps(old)),
        )
    
    assert get_profile(conn, "me") == profile


def test_saving_again_replaces_the_profile(conn, profile):
    save_profile(conn, "me", profile)
    changed = profile.model_copy(update={"shortcuts": {Shift.MORNING: "Bus alarm"}})

    save_profile(conn, "me", changed)

    assert get_profile(conn, "me") == changed


def test_someone_without_a_profile_gets_none(conn):
    assert get_profile(conn, "nobody") is None


def test_stops_come_from_every_profile(conn, profile):
    gym = Journey(**{**JOURNEYS[0], "board": "GYM"})
    save_profile(conn, "me", profile)
    save_profile(conn, "friend", profile.model_copy(update={"journeys": [gym]}))

    assert all_stop_ids(conn) == {"HOME", "WORK", "GYM"}
