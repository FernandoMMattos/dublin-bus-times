import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app import deps, main
from app.auth import create_user
from app.db import init_db
from app.notify import NotifyError, new_topic
from app.profiles import DUBLIN
from app.uptime import beat, last_outage, note_start

WEEK = {"start": "2026-12-14", "end": "2026-12-20"}


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_put_then_get_schedule(client):
    body = {"days": {"2026-12-14": "morning", "2026-12-15": "evening"}}

    put = client.put("/schedule", json=body)
    assert put.status_code == 200

    get = client.get("/schedule", params=WEEK)
    assert get.json() == body


def test_changing_one_day_keeps_the_rest(client):
    client.put(
        "/schedule", json={"days": {"2026-12-14": "morning", "2026-12-15": "off"}}
    )

    client.put("/schedule", json={"days": {"2026-12-15": "evening"}})

    response = client.get("/schedule", params=WEEK)
    assert response.json() == {
        "days": {"2026-12-14": "morning", "2026-12-15": "evening"}
    }


def test_invalid_plan_is_rejected(client):
    response = client.put("/schedule", json={"days": {"2026-12-14": "lunch"}})

    assert response.status_code == 422


def test_invalid_date_is_rejected(client):
    response = client.put("/schedule", json={"days": {"2026-13-45": "morning"}})

    assert response.status_code == 422


def test_end_before_start_is_rejected(client):
    response = client.get(
        "/schedule", params={"start": "2026-12-20", "end": "2026-12-14"}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "end must not be before start"}


def test_health_needs_no_token(anon_client):
    assert anon_client.get("/health").status_code == 200


def test_reading_needs_a_token(anon_client):
    response = anon_client.get("/schedule", params=WEEK)

    assert response.status_code == 401


def test_writing_needs_a_token(anon_client, conn):
    response = anon_client.put("/schedule", json={"days": {"2026-12-14": "off"}})

    assert response.status_code == 401
    assert conn.execute("SELECT COUNT(*) FROM schedule").fetchone() == (0,)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/schedule?start=2026-12-14&end=2026-12-20"),
        ("PUT", "/schedule"),
        ("GET", "/plans?start=2026-12-14&end=2026-12-20"),
        ("GET", "/profile"),
        ("PUT", "/profile"),
        ("GET", "/stops?q=home"),
        ("GET", "/stops/HOME"),
        ("GET", "/auth/me"),
        ("POST", "/auth/shortcut-key"),
        ("POST", "/auth/invites"),
        ("DELETE", "/auth/me"),
        ("GET", "/ntfy/topic"),
        ("POST", "/ntfy/topic"),
        ("POST", "/ntfy/test"),
    ],
)
def test_the_shortcut_key_only_works_for_plans(shortcut, method, path):
    assert shortcut.request(method, path).status_code == 401


def test_users_cannot_see_each_others_schedules(client, sign_in, conn):
    client.put("/schedule", json={"days": {"2026-12-14": "morning"}})
    create_user(conn, "friend")

    response = sign_in("friend").get("/schedule", params=WEEK)

    assert response.json() == {"days": {}}


PROFILE: dict[str, Any] = {
    "shifts": {"morning": {"default": "07:00"}, "evening": {"default": "14:00"}},
    "journeys": [
        {
            "label": "Bus",
            "board": "HOME",
            "alight": "WORK",
            "minutes_to_stop": 5,
            "minutes_from_stop": 3,
        }
    ],
}


def test_no_profile_yet_is_a_404(client):
    assert client.get("/profile").status_code == 404


def test_put_then_get_profile(client, loaded):
    client.put("/profile", json=PROFILE)

    body = client.get("/profile").json()

    assert body["journeys"][0]["board"] == "HOME"
    assert body["shifts"]["evening"]["default"] == "14:00:00"


def test_profile_missing_a_shift_is_rejected(client):
    broken = {**PROFILE, "shifts": {"morning": {"default": "07:00"}}}

    assert client.put("/profile", json=broken).status_code == 422
    assert client.get("/profile").status_code == 404


def test_profile_needs_a_token(anon_client):
    assert anon_client.get("/profile").status_code == 401
    assert anon_client.put("/profile", json=PROFILE).status_code == 401


def test_users_cannot_see_each_others_profiles(client, loaded, sign_in, conn):
    client.put("/profile", json=PROFILE)
    create_user(conn, "friend")

    response = sign_in("friend").get("/profile")

    assert response.status_code == 404


def boarding_at(stop_id: str) -> dict:
    return {**PROFILE, "journeys": [{**PROFILE["journeys"][0], "board": stop_id}]}


@pytest.fixture
def timetable_loads(monkeypatch):
    """Records background loads instead of running them."""
    loads = []
    monkeypatch.setattr(main, "run_apart", lambda job: loads.append(job.__name__))
    return loads


def test_profile_with_an_unknown_stop_is_rejected(client, loaded, timetable_loads):
    response = client.put("/profile", json=boarding_at("NOWHERE"))

    assert response.status_code == 422
    assert response.json()["detail"] == "unknown stops: NOWHERE"
    assert client.get("/profile").status_code == 404
    assert timetable_loads == []


def test_saving_a_new_stop_loads_its_timetable(client, loaded, timetable_loads):
    assert client.put("/profile", json=boarding_at("ELSEWHERE")).status_code == 200
    assert timetable_loads == ["load_new_timetables"]


def test_saving_loaded_stops_loads_nothing(client, loaded, timetable_loads):
    assert client.put("/profile", json=PROFILE).status_code == 200
    assert timetable_loads == []


def test_a_failed_background_load_is_logged(monkeypatch, caplog, tmp_path):
    def broken(conn, gtfs_dir):
        raise FileNotFoundError("no timetable files yet")

    monkeypatch.setattr(main, "GTFS_DIR", str(tmp_path))
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "load_new_stops", broken)

    main.load_new_timetables()

    assert "loading timetables for new stops failed" in caplog.text


def test_a_finished_background_load_logs_its_counts(monkeypatch, caplog, tmp_path):
    monkeypatch.setattr(main, "GTFS_DIR", str(tmp_path))
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "load_new_stops", lambda conn, gtfs_dir: {"luas": 3})
    caplog.set_level(logging.INFO)

    main.load_new_timetables()

    assert "timetables loaded for new stops: {'luas': 3}" in caplog.text


def test_background_load_needs_a_timetable_folder(monkeypatch, caplog):
    monkeypatch.setattr(main, "GTFS_DIR", None)

    main.load_new_timetables()

    assert "run load-gtfs" in caplog.text


def test_nightly_refresh_needs_a_timetable_folder(monkeypatch, caplog):
    monkeypatch.setattr(main, "GTFS_DIR", None)

    main.refresh_timetables()

    assert "GTFS_DIR is not set" in caplog.text


# Telling the owner when the nightly refresh fails


@pytest.fixture
def server_db(monkeypatch, tmp_path):
    """The database file main's background jobs open, with "me" as the owner."""
    path = tmp_path / "test.db"
    monkeypatch.setattr(main, "DB_PATH", str(path))
    monkeypatch.setattr(deps, "OWNER_ID", "me")
    conn = sqlite3.connect(path)
    init_db(conn)
    yield conn
    conn.close()


@pytest.fixture
def sent(monkeypatch):
    """The alerts main sends, kept here instead of going to ntfy."""
    sent = []

    def fake_send(client, topic, title, message, click=None, priority="high"):
        sent.append({"topic": topic, "title": title, "priority": priority})

    monkeypatch.setattr(main, "send", fake_send)
    return sent


def test_a_failed_refresh_tells_the_owner(server_db, sent, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    new_topic(server_db, "friend")
    mine = new_topic(server_db, "me")
    jobs = []

    def failed(job):
        jobs.append(job)
        return False

    monkeypatch.setattr(main, "run_apart", failed)

    main.refresh_or_tell_owner()

    assert jobs == [main.refresh_timetables]
    assert sent == [
        {"topic": mine, "title": "Timetable refresh failed", "priority": "default"}
    ]
    assert mine not in caplog.text


def test_a_good_refresh_tells_nobody(server_db, sent, monkeypatch):
    new_topic(server_db, "me")
    monkeypatch.setattr(main, "run_apart", lambda job: True)

    main.refresh_or_tell_owner()

    assert sent == []


def test_nobody_is_told_without_an_owner(server_db, sent, monkeypatch, caplog):
    new_topic(server_db, "me")
    monkeypatch.setattr(deps, "OWNER_ID", None)

    main.tell_owner("Timetable refresh failed", "The old one is still in use.")

    assert sent == []
    assert "OWNER_ID is not set" in caplog.text


def test_an_owner_without_notifications_isnt_told(server_db, sent, caplog):
    main.tell_owner("Timetable refresh failed", "The old one is still in use.")

    assert sent == []
    assert "the owner has no ntfy topic" in caplog.text


def test_ntfy_being_down_is_logged(server_db, monkeypatch, caplog):
    new_topic(server_db, "me")

    def down(*args, **kwargs):
        raise NotifyError("couldn't reach ntfy: ConnectError")

    monkeypatch.setattr(main, "send", down)

    main.tell_owner("Timetable refresh failed", "The old one is still in use.")

    assert "couldn't tell the owner: couldn't reach ntfy" in caplog.text


def test_search_stops(client, loaded):
    response = client.get("/stops", params={"q": "home"})
    assert response.status_code == 200
    assert response.json() == [
        {
            "id": "HOME",
            "code": "301",
            "name": "Home Park",
            "serves": [{"route": "39A", "towards": "City Centre"}],
        }
    ]


def test_stop_search_needs_two_letters(client):
    assert client.get("/stops", params={"q": "h"}).status_code == 422


def test_stop_search_needs_a_token(anon_client):
    assert anon_client.get("/stops", params={"q": "home"}).status_code == 401


def test_read_one_stop(client, loaded):
    response = client.get("/stops/WORK")
    assert response.status_code == 200
    assert response.json() == {
        "id": "WORK",
        "code": "303",
        "name": "Work Quay",
        "serves": [{"route": "39A", "towards": "Heading Home"}],
    }


def test_read_an_unknown_stop(client, loaded):
    response = client.get("/stops/NOWHERE")
    assert response.status_code == 404
    assert response.json()["detail"] == "unknown stop"


def test_reading_a_stop_needs_a_token(anon_client):
    assert anon_client.get("/stops/HOME").status_code == 401


def test_status_without_an_outage(client):
    assert client.get("/status").json() == {"outage": None}


def test_status_needs_no_sign_in(anon_client):
    assert anon_client.get("/status").status_code == 200


def test_status_shows_a_recent_outage(client, conn):
    beat(conn, datetime(2026, 12, 14, 5, 0, tzinfo=UTC))
    note_start(conn, datetime(2026, 12, 14, 5, 40, tzinfo=UTC))
    main.app.dependency_overrides[main.get_now] = lambda: datetime(
        2026, 12, 14, 9, 0, tzinfo=DUBLIN
    )

    response = client.get("/status")

    assert response.json() == {
        "outage": {"started": "2026-12-14T05:00:00Z", "ended": "2026-12-14T05:40:00Z"}
    }


def test_a_restart_after_a_long_gap_is_saved_and_logged(server_db, caplog):
    beat(server_db, datetime.now(UTC) - timedelta(hours=1))

    main.note_restart()

    assert last_outage(server_db, datetime.now(UTC)) is not None
    assert "the server was down" in caplog.text


def test_a_failed_outage_check_doesnt_stop_the_Server(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "missing" / "test.db"))
    main.note_restart()
    assert "couldn't check whether the server was down" in caplog.text


def test_the_heartbeat_is_saved(server_db):
    beat(server_db, datetime.now(UTC) - timedelta(hours=1))

    main.heartbeat()

    assert note_start(server_db, datetime.now(UTC)) is None
