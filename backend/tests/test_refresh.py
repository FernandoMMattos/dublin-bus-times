import zipfile
from datetime import datetime

import httpx
import pytest

from app.profiles import DUBLIN
from app.refresh import (
    REFRESH_AT,
    all_stop_ids,
    refresh_feeds,
    refresh_nightly,
    seconds_until,
)

PROFILE = """\
name: me
shifts:
  morning:
    default: "07:00"
journeys:
  - label: Bus
    board: HOME
    alight: WORK
    minutes_to_stop: 5
    minutes_from_stop: 5
"""


@pytest.fixture
def profiles_dir(tmp_path):
    path = tmp_path / "profiles"
    path.mkdir()
    (path / "me.yaml").write_text(PROFILE)
    return path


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


def test_stops_come_from_every_profile(profiles_dir):
    other = PROFILE.replace("HOME", "GYM").replace("name: me", "name: friend")
    (profiles_dir / "friend.yaml").write_text(other)

    assert all_stop_ids(profiles_dir) == {"HOME", "WORK", "GYM"}


def test_first_refresh_downloads_and_loads(conn, feed, profiles_dir, gtfs_dir):
    counts = refresh_feeds(conn, fake_tfi(feed.read_bytes()), profiles_dir, gtfs_dir)

    assert counts == {"GTFS_Dublin_Bus": 3, "GTFS_LUAS": 3}
    assert (gtfs_dir / "GTFS_Dublin_Bus.zip").read_bytes() == feed.read_bytes()


def test_unchanged_timetables_are_not_reloaded(conn, feed, profiles_dir, gtfs_dir):
    client = fake_tfi(feed.read_bytes())
    refresh_feeds(conn, client, profiles_dir, gtfs_dir)

    assert refresh_feeds(conn, client, profiles_dir, gtfs_dir) is None


def test_force_reloads_unchanged_timetables(conn, feed, profiles_dir, gtfs_dir):
    client = fake_tfi(feed.read_bytes())
    refresh_feeds(conn, client, profiles_dir, gtfs_dir)

    counts = refresh_feeds(conn, client, profiles_dir, gtfs_dir, force=True)
    assert counts == {"GTFS_Dublin_Bus": 3, "GTFS_LUAS": 3}


def test_failed_download_keeps_old_timetables(conn, feed, profiles_dir, gtfs_dir):
    refresh_feeds(conn, fake_tfi(feed.read_bytes()), profiles_dir, gtfs_dir)

    with pytest.raises(httpx.HTTPStatusError):
        refresh_feeds(conn, fake_tfi(b"", status=503), profiles_dir, gtfs_dir)
    assert trip_count(conn) == 6


def test_broken_download_keeps_old_timetable_and_retries(
    conn, feed, profiles_dir, gtfs_dir
):
    good = fake_tfi(feed.read_bytes())
    refresh_feeds(conn, good, profiles_dir, gtfs_dir)

    with pytest.raises(zipfile.BadZipFile):
        refresh_feeds(conn, fake_tfi(b"not a zip"), profiles_dir, gtfs_dir)
    assert trip_count(conn) == 6
    assert (gtfs_dir / "GTFS_LUAS.zip").read_bytes() == feed.read_bytes()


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


class StopAfter:
    """Stands in for threading.Event: lets the loop run `rounds` times."""

    def __init__(self, rounds: int) -> None:
        self.rounds = rounds
        self.waits: list[float] = []

    def wait(self, timeout: float) -> bool:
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
