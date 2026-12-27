import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import cli
from app.auth import create_user
from app.db import init_db
from app.gtfs import NoTripsError
from app.invites import invited_user
from app.notify import topic_for
from app.passkeys import APP_ORIGIN
from app.profiles import get_profile, load_profile, save_profile

EXAMPLE_PROFILE = Path(__file__).parent.parent / "profiles" / "example.yaml"


@pytest.fixture
def refresh(monkeypatch, tmp_path):
    def run(result):
        def fake_refresh(*args, **kwargs):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(cli, "DB_PATH", tmp_path / "test.db")
        monkeypatch.setattr(cli, "refresh_feeds", fake_refresh)
        monkeypatch.setattr("sys.argv", ["cli", "refresh-gtfs", "data"])
        cli.main()

    return run


def test_refresh_shows_what_it_loaded(refresh, capsys):
    refresh({"GTFS_LUAS": 12})
    assert "GTFS_LUAS: 12 trips" in capsys.readouterr().out


def test_refresh_with_unchanged_timetables(refresh, capsys):
    refresh(None)
    assert "unchanged" in capsys.readouterr().out


def test_refresh_without_trips_explains_the_problem(refresh, capsys):
    with pytest.raises(SystemExit) as error:
        refresh(NoTripsError())
    assert error.value.code == 1
    assert "No trips found" in capsys.readouterr().err


@pytest.fixture
def notify_test(monkeypatch, admin):
    """Give "me" a topic, then run notify-test and return the topic and tap
    link of each test sent."""
    monkeypatch.setenv("NTFY_TOPIC", "bus-test")
    admin("import-topic", "me")

    def run(*args: str) -> list[tuple[str, str | None]]:
        sent = []
        monkeypatch.setattr(
            cli,
            "send_test",
            lambda client, topic, click=None: sent.append((topic, click)),
        )
        admin("notify-test", "me", *args)
        return sent

    return run


def test_notify_test_can_run_a_shortcut_when_tapped(notify_test):
    sent = notify_test("--shortcut", "Click test")
    assert sent == [("bus-test", "shortcuts://run-shortcut?name=Click%20test")]


def test_notify_test_without_a_shortcut_has_no_link(notify_test):
    assert notify_test() == [("bus-test", None)]


@pytest.fixture
def admin(monkeypatch, tmp_path):
    """Run an admin command on a fresh database that has the user "me"."""
    db = tmp_path / "test.db"
    conn = sqlite3.connect(db)
    init_db(conn)
    create_user(conn, "me")
    monkeypatch.setattr(cli, "DB_PATH", db)

    def run(*args: str) -> sqlite3.Connection:
        monkeypatch.setattr("sys.argv", ["cli", *args])
        cli.main()
        return conn

    yield run
    conn.close()


def test_import_profile_saves_it_in_the_database(admin, capsys):
    conn = admin("import-profile", "me", str(EXAMPLE_PROFILE))

    assert get_profile(conn, "me") == load_profile(EXAMPLE_PROFILE)
    assert "Saved the profile for me" in capsys.readouterr().out


def test_import_profile_needs_an_existing_user(admin, capsys):
    with pytest.raises(SystemExit) as error:
        admin("import-profile", "nobody", str(EXAMPLE_PROFILE))

    assert error.value.code == 1
    assert "create-user" in capsys.readouterr().err


def test_load_gtfs_loads_trips_for_the_saved_stops(admin, feed, capsys):
    conn = admin("import-profile", "me", str(EXAMPLE_PROFILE))
    profile = get_profile(conn, "me")

    assert profile is not None

    bus = profile.journeys[0].model_copy(update={"board": "HOME", "alight": "WORK"})
    save_profile(conn, "me", profile.model_copy(update={"journeys": [bus]}))

    admin("load-gtfs", str(feed))

    assert "feed: 3 trips" in capsys.readouterr().out


def test_invite_makes_the_user_and_prints_a_link(admin, capsys):
    conn = admin("invite", "anna")

    out = capsys.readouterr().out
    assert "Created the user anna" in out
    link = out.splitlines()[-1]
    assert link.startswith(f"{APP_ORIGIN}/#invite=")
    token = link.removeprefix(f"{APP_ORIGIN}/#invite=")
    assert invited_user(conn, token, datetime.now(UTC)) == "anna"


def test_invite_for_an_existing_user_adds_to_their_account(admin, capsys):
    conn = admin("invite", "me")

    out = capsys.readouterr().out
    assert "Created" not in out
    token = out.splitlines()[-1].removeprefix(f"{APP_ORIGIN}/#invite=")
    assert invited_user(conn, token, datetime.now(UTC)) == "me"


def test_import_topic_saves_it_without_printing_it(admin, monkeypatch, capsys):
    monkeypatch.setenv("NTFY_TOPIC", "bus-secret-topic")

    conn = admin("import-topic", "me")

    assert topic_for(conn, "me") == "bus-secret-topic"
    assert "bus-secret-topic" not in capsys.readouterr().out


def test_import_topic_needs_ntfy_topic(admin, monkeypatch, capsys):
    monkeypatch.delenv("NTFY_TOPIC", raising=False)

    with pytest.raises(SystemExit) as error:
        admin("import-topic", "me")

    assert error.value.code == 1
    assert "NTFY_TOPIC is not set" in capsys.readouterr().err


def test_import_topic_for_an_unknown_user(admin, monkeypatch, capsys):
    monkeypatch.setenv("NTFY_TOPIC", "bus-secret-topic")

    with pytest.raises(SystemExit) as error:
        admin("import-topic", "nobody")

    assert error.value.code == 1
    assert "No user called 'nobody'" in capsys.readouterr().err


def test_notify_test_without_a_topic(admin, capsys):
    with pytest.raises(SystemExit) as error:
        admin("notify-test", "me")

    assert error.value.code == 1
    assert "No ntfy topic for 'me'" in capsys.readouterr().err
