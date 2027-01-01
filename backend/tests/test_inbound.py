from datetime import date

import pytest

from app import inbound_routes
from app.auth import create_user
from app.db import init_db
from app.inbound import address_with, confirm_link_in, new_email_key, user_for_address
from app.notify import NotifyError, new_topic
from app.schedule import DayPlan, get_days

SECRET = "test-secret"
MONDAY = date(2026, 12, 28)
TUESDAY = date(2026, 12, 29)

# A short schedule email, with a made-up name.
SCHEDULE = """Hi Alex Example,
28/12/2026 - 03/01/2027
--------------------------------
Monday - 28/12
No Shifts
--------------------------------
Tuesday - 29/12
14:00 - 22:00
Sales Assistant
--------------------------------
"""
BIZIMPLY = "Bizimply <no-reply@bizimply.com>"
GMAIL = "Gmail Team <forwarding-noreply@google.com>"

# Gmail's confirmation email, shortened, with made-up links.
CONFIRM = "https://mail-settings.google.com/mail/vf-%5BAbC1_x-Y2%5D-zZ9"
CANCEL = "https://mail-settings.google.com/mail/uf-%5BDeF3_q-R4%5D-zZ9"
GMAIL_EMAIL = f"""alex@example.com has requested to automatically forward mail to your email
address base+key@cloudmailin.net.

To allow alex@example.com to automatically forward mail to your address,
please click the link below to confirm the request:

{CONFIRM}

If you accidentally clicked the link, click this link to cancel this
verification:
{CANCEL}

To learn more about why you might have received this message, please
visit: http://support.google.com/mail/bin/answer.py?answer=184973.
"""


def address(key):
    return f"base+{key}@cloudmailin.net"


def test_an_address_finds_whose_it_is(conn):
    key = new_email_key(conn, "me")

    assert user_for_address(conn, address(key)) == "me"
    assert user_for_address(conn, address(key).upper()) == "me"


@pytest.mark.parametrize(
    "to", ["base@cloudmailin.net", "base+0123abcd@cloudmailin.net", ""]
)
def test_an_address_without_a_known_key_is_nobodys(conn, to):
    new_email_key(conn, "me")

    assert user_for_address(conn, to) is None


def test_a_new_key_turns_the_old_address_off(conn):
    old = new_email_key(conn, "me")

    new = new_email_key(conn, "me")

    assert user_for_address(conn, address(old)) is None
    assert user_for_address(conn, address(new)) == "me"


def test_the_confirm_link_comes_from_gmails_email():
    assert confirm_link_in(GMAIL_EMAIL) == CONFIRM


def test_the_cancel_link_is_never_taken():
    assert confirm_link_in(f"Cancel: {CANCEL}\nConfirm: {CONFIRM}") == CONFIRM


def test_the_link_ends_before_html_around_it():
    assert confirm_link_in(f'<a href="{CONFIRM}">{CONFIRM}</a>') == CONFIRM


@pytest.mark.parametrize(
    "body",
    [
        "Your schedule",
        CANCEL,
        "http://mail-settings.google.com/mail/vf-abc",
        "https://evil.example.com/mail/vf-abc",
        "https://evilgoogle.com/mail/vf-abc",
        "https://evil.example.com@mail-settings.google.com/mail/vf-abc",
        "https://google.com.evil.example.com/mail/vf-abc",
    ],
)
def test_only_a_google_confirm_link_is_taken(body):
    assert confirm_link_in(body) is None


def test_an_old_code_column_becomes_the_link_column(conn):
    conn.execute("DROP TABLE email_keys")
    conn.execute(
        "CREATE TABLE email_keys (user_id TEXT PRIMARY KEY, key_hash TEXT NOT NULL"
        " UNIQUE, gmail_code TEXT, last_email_at TEXT, days_changed INTEGER)"
    )
    conn.execute(
        "INSERT INTO email_keys VALUES ('me', 'hash', '123456789', NULL, NULL)"
    )

    init_db(conn)
    init_db(conn)

    columns = [row[1] for row in conn.execute("PRAGMA table_info(email_keys)")]
    assert "gmail_code" not in columns
    assert conn.execute("SELECT user_id, gmail_link FROM email_keys").fetchall() == [
        ("me", None)
    ]


# What CloudMailin posts


@pytest.fixture
def cloudmailin(anon_client, monkeypatch):
    """Posts emails like CloudMailin, with the secret header."""
    monkeypatch.setattr(inbound_routes, "INBOUND_SECRET", SECRET)
    anon_client.headers["Authorization"] = f"Bearer {SECRET}"
    return anon_client


@pytest.fixture
def my_address(conn):
    return address(new_email_key(conn, "me"))


@pytest.fixture
def alerts(monkeypatch, conn):
    """Turns on "me"'s notifications and keeps what would go to ntfy."""
    topic = new_topic(conn, "me")
    sent = []

    def send(client, to_topic, title, message):
        assert to_topic == topic
        sent.append(message)

    monkeypatch.setattr(inbound_routes, "send", send)
    return sent


def post(
    client,
    to,
    sender=BIZIMPLY,
    subject="Your Schedule",
    plain=SCHEDULE,
    html="<p>ignored</p>",
):
    return client.post(
        "/inbound/email",
        json={
            "envelope": {"to": to, "from": "bounce@example.com"},
            "headers": {"from": sender, "subject": subject},
            "plain": plain,
            "html": html,
            "attachments": [],
        },
    )


def last_email(conn):
    return conn.execute(
        "SELECT gmail_link, last_email_at, days_changed FROM email_keys"
    ).fetchone()


@pytest.mark.parametrize("header", [None, "Bearer wrong", f"Basic {SECRET}"])
def test_emails_need_the_secret(cloudmailin, my_address, header):
    if header is None:
        del cloudmailin.headers["Authorization"]
    else:
        cloudmailin.headers["Authorization"] = header

    assert post(cloudmailin, my_address).status_code == 401


def test_without_a_secret_set_every_email_is_refused(
    cloudmailin, my_address, monkeypatch
):
    monkeypatch.setattr(inbound_routes, "INBOUND_SECRET", None)
    cloudmailin.headers["Authorization"] = "Bearer None"

    assert post(cloudmailin, my_address).status_code == 401


def test_an_unknown_address_bounces(cloudmailin, conn):
    response = post(cloudmailin, address("0123abcd"))

    assert response.status_code == 404


def test_a_schedule_email_fills_the_week(cloudmailin, my_address, alerts, conn):
    response = post(cloudmailin, my_address)

    assert response.status_code == 204
    assert get_days(conn, "me", MONDAY, TUESDAY) == {
        MONDAY: DayPlan.OFF,
        TUESDAY: DayPlan.EVENING,
    }
    assert alerts == ["Your week was updated: 2 days changed."]
    _, last_email_at, days_changed = last_email(conn)
    assert last_email_at is not None
    assert days_changed == 2


def test_an_updated_email_says_how_many_days_changed(
    cloudmailin, my_address, alerts, conn
):
    post(cloudmailin, my_address)

    post(cloudmailin, my_address, plain=SCHEDULE.replace("14:00", "07:00"))

    assert alerts[-1] == "Your week was updated: 1 day changed."
    assert get_days(conn, "me", TUESDAY, TUESDAY) == {TUESDAY: DayPlan.MORNING}


def test_the_same_email_again_sends_no_alert(cloudmailin, my_address, alerts, conn):
    post(cloudmailin, my_address)

    post(cloudmailin, my_address)

    assert len(alerts) == 1
    assert last_email(conn)[2] == 0


def test_an_unreadable_schedule_email_is_accepted_and_said(
    cloudmailin, my_address, alerts, conn
):
    response = post(cloudmailin, my_address, plain="Hi Alex Example, no rota")

    assert response.status_code == 204
    assert get_days(conn, "me", MONDAY, TUESDAY) == {}
    assert alerts == ["Couldn't read this week's email. Set your week by hand."]
    _, last_email_at, days_changed = last_email(conn)
    assert last_email_at is not None
    assert days_changed is None


def test_gmails_confirm_link_is_kept(cloudmailin, my_address, alerts, conn, caplog):
    response = post(cloudmailin, my_address, sender=GMAIL, plain=GMAIL_EMAIL)

    assert response.status_code == 204
    assert last_email(conn)[0] == CONFIRM
    assert alerts == []
    assert "me got a Gmail confirmation link" in caplog.text
    assert CONFIRM not in caplog.text


def test_the_link_is_found_in_an_html_only_email(cloudmailin, my_address, conn):
    post(
        cloudmailin,
        my_address,
        sender=GMAIL,
        plain=None,
        html=f'<p>Confirm: <a href="{CONFIRM}">{CONFIRM}</a></p>',
    )

    assert last_email(conn)[0] == CONFIRM


def test_a_gmail_email_without_a_link_is_logged(cloudmailin, my_address, conn, caplog):
    response = post(
        cloudmailin, my_address, sender=GMAIL, plain="Alex Example wants to forward"
    )

    assert response.status_code == 204
    assert last_email(conn)[0] is None
    assert "me got an email from Gmail with no link in it" in caplog.text
    assert "Alex" not in caplog.text


def test_other_emails_are_accepted_and_ignored(cloudmailin, my_address, alerts, conn):
    response = post(cloudmailin, my_address, sender="someone@example.com")

    assert response.status_code == 204
    assert get_days(conn, "me", MONDAY, TUESDAY) == {}
    assert alerts == []


def test_the_week_is_saved_without_notifications(cloudmailin, my_address, conn):
    post(cloudmailin, my_address)

    assert get_days(conn, "me", MONDAY, MONDAY) == {MONDAY: DayPlan.OFF}


def test_the_week_is_saved_when_ntfy_is_down(
    cloudmailin, my_address, conn, monkeypatch, caplog
):
    new_topic(conn, "me")

    def ntfy_down(client, topic, title, message):
        raise NotifyError("couldn't reach ntfy: ConnectError")

    monkeypatch.setattr(inbound_routes, "send", ntfy_down)

    assert post(cloudmailin, my_address).status_code == 204
    assert get_days(conn, "me", MONDAY, MONDAY) == {MONDAY: DayPlan.OFF}
    assert "schedule email alert for me failed" in caplog.text


def test_the_logs_never_have_the_emails_text(cloudmailin, my_address, caplog):
    post(cloudmailin, my_address)
    post(cloudmailin, my_address, plain="Hi Alex Example, no rota")
    post(cloudmailin, my_address, sender="Alex Example <alex@example.com>")

    assert "me's schedule email changed 2 days" in caplog.text
    assert "Alex" not in caplog.text
    assert "alex@" not in caplog.text


# The Account tab

BASE = "base@cloudmailin.net"


@pytest.fixture
def base_address(monkeypatch):
    monkeypatch.setattr(inbound_routes, "INBOUND_ADDRESS", BASE)


def test_the_key_goes_after_a_plus():
    assert address_with(BASE, "00ff") == "base+00ff@cloudmailin.net"


def test_no_address_yet(client):
    response = client.get("/inbound/address")

    assert response.status_code == 200
    assert response.json() == {
        "has_address": False,
        "gmail_link": None,
        "last_email_at": None,
        "days_changed": None,
    }


def test_make_an_address(client, conn, base_address):
    address = client.post("/inbound/address").json()["address"]

    assert address.startswith("base+")
    assert address.endswith("@cloudmailin.net")
    assert user_for_address(conn, address) == "me"
    assert client.get("/inbound/address").json()["has_address"] is True


def test_a_new_address_turns_the_old_one_off(client, conn, base_address):
    old = client.post("/inbound/address").json()["address"]

    new = client.post("/inbound/address").json()["address"]

    assert user_for_address(conn, old) is None
    assert user_for_address(conn, new) == "me"


def test_no_address_without_the_base(client, conn):
    response = client.post("/inbound/address")

    assert response.status_code == 503
    assert response.json()["detail"] == inbound_routes.NOT_SET_UP
    assert client.get("/inbound/address").json()["has_address"] is False


def test_the_status_shows_what_came(client, cloudmailin, base_address):
    address = client.post("/inbound/address").json()["address"]
    post(cloudmailin, address, sender=GMAIL, plain=GMAIL_EMAIL)
    post(cloudmailin, address)

    status = client.get("/inbound/address").json()

    assert status["has_address"] is True
    assert status["gmail_link"] == CONFIRM
    assert status["last_email_at"].endswith("Z")
    assert status["days_changed"] == 2


def test_users_cannot_see_each_others_status(
    client, sign_in, cloudmailin, conn, base_address
):
    address = client.post("/inbound/address").json()["address"]
    post(cloudmailin, address, sender=GMAIL, plain=GMAIL_EMAIL)
    create_user(conn, "friend")

    status = sign_in("friend").get("/inbound/address").json()

    assert status["has_address"] is False
    assert status["gmail_link"] is None


def test_addresses_need_signing_in(anon_client, base_address):
    assert anon_client.get("/inbound/address").status_code == 401
    assert anon_client.post("/inbound/address").status_code == 401


def test_the_logs_never_have_the_address(client, caplog, base_address):
    address = client.post("/inbound/address").json()["address"]

    assert "me made a new schedule email address" in caplog.text
    assert address.split("@")[0] not in caplog.text
