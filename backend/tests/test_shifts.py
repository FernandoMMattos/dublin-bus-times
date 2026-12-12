from datetime import date, time, timedelta

import pytest

from app.shifts import Shift, shift_start


@pytest.mark.parametrize(
    "shift, day, expected",
    [
        pytest.param(Shift.MORNING, date(2026, 12, 14), time(7, 0), id="morning-weekday"),
        pytest.param(Shift.MORNING, date(2026, 12, 12), time(7, 0), id="morning-saturday"),
        pytest.param(Shift.MORNING, date(2026, 12, 13), time(8, 0), id="morning-sunday"),
        pytest.param(Shift.EVENING, date(2026, 12, 15), time(14, 0), id="evening-weekday"),
        pytest.param(Shift.EVENING, date(2026, 12, 13), time(14, 0), id="evening-sunday"),
    ],
)
def test_shift_start_time(shift, day, expected):
    assert shift_start(shift, day).time() == expected


@pytest.mark.parametrize(
    "day, expected_offset",
    [
        pytest.param(date(2026, 12, 13), timedelta(hours=0), id="winter"),
        pytest.param(date(2027, 3, 28), timedelta(hours=1), id="clocks-go-forward-day"),
        pytest.param(date(2027, 6, 14), timedelta(hours=1), id="summer"),
    ],
)
def test_shift_start_uses_dublin_offset(day, expected_offset):
    assert shift_start(Shift.MORNING, day).utcoffset() == expected_offset