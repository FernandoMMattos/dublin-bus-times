from datetime import date, time

import pytest

from app.schedule_email import UnreadableEmail, read_schedule_email

# Laid out like a real one, with a made-up person and shop.
EMAIL = """Hi Alex Example,
This is your updated Schedule Schedule from Example Shop
28/12/2026 - 03/01/2027
Schedule Message:


--------------------------------

Monday - 28/12
No Shifts
--------------------------------
Tuesday - 29/12
14:00 - 22:00
Sales Assistant
--------------------------------
Wednesday - 30/12
07:00 - 15:00
Sales Assistant
--------------------------------
Thursday - 31/12
11:00 - 19:30
Sales Assistant
--------------------------------
Friday - 01/01
All Day
UNAVAILABLE
--------------------------------
Saturday - 02/01
14:00 - 22:00
Sales Assistant
--------------------------------
Sunday - 03/01
No Shifts
--------------------------------
"""


def test_every_day_gets_its_start_or_none_if_off():
    assert read_schedule_email(EMAIL) == {
        date(2026, 12, 28): None,
        date(2026, 12, 29): time(14, 0),
        date(2026, 12, 30): time(7, 0),
        date(2026, 12, 31): time(11, 0),
        date(2027, 1, 1): None,  # the year comes from the week, not the day
        date(2027, 1, 2): time(14, 0),
        date(2027, 1, 3): None,
    }


def test_windows_line_endings_are_read_the_same():
    crlf = EMAIL.replace("\n", "\r\n")

    assert read_schedule_email(crlf) == read_schedule_email(EMAIL)


def test_a_day_with_two_shifts_starts_at_the_first():
    email = EMAIL.replace(
        "11:00 - 19:30\nSales Assistant",
        "16:00 - 20:00\nSales Assistant\n09:00 - 13:00\nStock Room",
    )

    assert read_schedule_email(email)[date(2026, 12, 31)] == time(9, 0)


def test_something_else_on_a_day_is_an_error_not_a_day_off():
    email = EMAIL.replace("All Day\nUNAVAILABLE", "Annual Leave")

    with pytest.raises(UnreadableEmail, match="Friday - 01/01"):
        read_schedule_email(email)


def test_a_day_outside_the_week_is_an_error():
    email = EMAIL.replace("Sunday - 03/01", "Sunday - 10/01")

    with pytest.raises(UnreadableEmail, match="isn't in the week"):
        read_schedule_email(email)


@pytest.mark.parametrize(
    "text",
    [
        "Your order has shipped",
        "Hi,\n28/12/2026 - 03/01/2027\nNothing planned yet",
    ],
)
def test_an_email_that_isnt_a_schedule_is_an_error(text):
    with pytest.raises(UnreadableEmail):
        read_schedule_email(text)
