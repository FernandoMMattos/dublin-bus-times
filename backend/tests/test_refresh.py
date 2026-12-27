import os
import threading
import zipfile
from datetime import datetime
from functools import partial

import httpx
import pytest

from app import refresh
from app.gtfs import unloaded_stops
from app.profiles import DUBLIN, Profile, save_profile
from app.refresh import (
    LOAD_LOCK,
    REFRESH_AT,
    load_new_stops,
    refresh_feeds,
    refresh_nightly,
    run_apart,
    seconds_until,
)

PROFILE = Profile.model_validate(
    {
        "shifts": {"morning": {"default": "07:00"}, "evening": {"default": "14:00"}},
        "journeys": [
            {
                "label": "Bus",
                "board": "HOME",
                "alight": "WORK",
                "minutes_to_stop": 5,
                "minutes_from_stop": 5,
            }
        ],
    }
)


@pytest.fixture(autouse=True)
def my_profile(conn):
    """The refresh loads trips for the stops in the saved profiles."""
    save_profile(conn, "me", PROFILE)


@pytest.fixture
def gtfs_dir(tmp_path):
    return tmp_path / "gtfs"


def fake_tfi(content: bytes, status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=content)

    return httpx.Client(transport=httpx.MockTransport(handler))


def trip_count(conn) -> int:
    (count,) = conn.execute("SELECT COUNT(*) FROM gtfs_trips").fetchone()
    return count


def test_first_refresh_downloads_and_loads(conn, feed, gtfs_dir):
    counts = refresh_feeds(conn, fake_tfi(feed.read_bytes()), gtfs_dir)

    assert counts == {"GTFS_Dublin_Bus": 3, "GTFS_LUAS": 3}
    assert (gtfs_dir / "GTFS_Dublin_Bus.zip").read_bytes() == feed.read_bytes()


def test_unchanged_timetables_are_not_reloaded(conn, feed, gtfs_dir):
    client = fake_tfi(feed.read_bytes())
    refresh_feeds(conn, client, gtfs_dir)

    assert refresh_feeds(conn, client, gtfs_dir) is None


def test_force_reloads_unchanged_timetables(conn, feed, gtfs_dir):
    client = fake_tfi(feed.read_bytes())
    refresh_feeds(conn, client, gtfs_dir)

    counts = refresh_feeds(conn, client, gtfs_dir, force=True)
    assert counts == {"GTFS_Dublin_Bus": 3, "GTFS_LUAS": 3}


def test_failed_download_keeps_old_timetables(conn, feed, gtfs_dir):
    refresh_feeds(conn, fake_tfi(feed.read_bytes()), gtfs_dir)

    with pytest.raises(httpx.HTTPStatusError):
        refresh_feeds(conn, fake_tfi(b"", status=503), gtfs_dir)
    assert trip_count(conn) == 6


def test_broken_download_keeps_old_timetable_and_retries(conn, feed, gtfs_dir):
    good = fake_tfi(feed.read_bytes())
    refresh_feeds(conn, good, gtfs_dir)

    with pytest.raises(zipfile.BadZipFile):
        refresh_feeds(conn, fake_tfi(b"not a zip"), gtfs_dir)
    assert trip_count(conn) == 6
    assert (gtfs_dir / "GTFS_LUAS.zip").read_bytes() == feed.read_bytes()


def boarding_at(stop_id: str) -> Profile:
    journey = PROFILE.journeys[0].model_copy(update={"board": stop_id})
    return PROFILE.model_copy(update={"journeys": [journey]})


@pytest.fixture
def refreshed(conn, feed, gtfs_dir):
    """Timetables downloaded into gtfs_dir and loaded for my stops."""
    refresh_feeds(conn, fake_tfi(feed.read_bytes()), gtfs_dir)
    return gtfs_dir


def test_a_new_stop_in_a_profile_gets_loaded(conn, refreshed):
    save_profile(conn, "friend", boarding_at("MIDDLE"))
    assert unloaded_stops(conn, {"MIDDLE"}) == {"MIDDLE"}

    assert load_new_stops(conn, refreshed) is not None
    assert unloaded_stops(conn, {"MIDDLE"}) == set()


def test_nothing_loads_when_every_stop_is_loaded(conn, refreshed):
    assert load_new_stops(conn, refreshed) is None


def test_unknown_stops_dont_cause_a_load(conn, refreshed):
    save_profile(conn, "friend", boarding_at("NOWHERE"))

    assert load_new_stops(conn, refreshed) is None


def test_every_load_holds_the_lock(conn, feed, gtfs_dir, monkeypatch):
    held = []
    real_load_feeds = refresh.load_feeds

    def spy(*args):
        held.append(LOAD_LOCK.locked())
        return real_load_feeds(*args)

    monkeypatch.setattr(refresh, "load_feeds", spy)
    refresh_feeds(conn, fake_tfi(feed.read_bytes()), gtfs_dir)
    save_profile(conn, "friend", boarding_at("MIDDLE"))
    load_new_stops(conn, gtfs_dir)

    assert held == [True, True]


# Jobs for run_apart. The child process imports this file to find them, so
# they have to be plain functions here, not lambdas or functions inside a test.
def write_pid(path):
    path.write_text(str(os.getpid()))


def crash():
    raise RuntimeError("the load broke")


def test_a_job_runs_in_a_process_of_its_own(tmp_path):
    pid_file = tmp_path / "pid"

    assert run_apart(partial(write_pid, pid_file)) is True

    assert int(pid_file.read_text()) != os.getpid()


def test_a_job_that_fails_is_logged(caplog):
    assert run_apart(crash) is False

    assert "crash stopped with exit code 1" in caplog.text


def test_a_job_holds_the_lock_while_it_runs(monkeypatch):
    held = []

    class Child:
        """Stands in for the child process, to look at the lock while it runs."""

        exitcode = 0

        def __init__(self, target):
            pass

        def start(self):
            held.append(LOAD_LOCK.locked())

        def join(self):
            pass

    monkeypatch.setattr(refresh.SPAWN, "Process", Child)

    run_apart(crash)

    assert held == [True]
    assert not LOAD_LOCK.locked()


HOUR = 3600


@pytest.mark.parametrize(
    "now, hours",
    [
        pytest.param(datetime(2026, 12, 17, 1, 30), 2, id="earlier-same-night"),
        pytest.param(
            datetime(2026, 12, 17, 3, 30), 24, id="exactly-now-means-tomorrow"
        ),
        pytest.param(datetime(2026, 12, 17, 22, 0), 5.5, id="evening-before"),
        pytest.param(datetime(2027, 3, 28, 0, 0), 2.5, id="clocks-forward-night"),
        pytest.param(datetime(2027, 10, 31, 0, 0), 4.5, id="clocks-back-night"),
    ],
)
def test_seconds_until(now, hours):
    now = now.replace(tzinfo=DUBLIN)
    assert seconds_until(REFRESH_AT, now) == hours * HOUR


class StopAfter(threading.Event):
    """A stop event whose wait lets the loop run `rounds` times."""

    def __init__(self, rounds: int) -> None:
        super().__init__()
        self.rounds = rounds
        self.waits: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        self.rounds -= 1
        return self.rounds < 0


def test_nightly_refresh_survives_a_failed_night(caplog):
    calls = []

    def run():
        calls.append(len(calls))
        if len(calls) == 1:
            raise httpx.ConnectError("TFI is down")

    stop = StopAfter(rounds=2)
    refresh_nightly(
        stop, run, clock=lambda: datetime(2026, 12, 17, 1, 30, tzinfo=DUBLIN)
    )

    assert calls == [0, 1]
    assert stop.waits == [2 * HOUR, 2 * HOUR, 2 * HOUR]
    assert "timetable refresh failed" in caplog.text
