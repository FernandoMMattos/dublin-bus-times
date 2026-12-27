import filecmp
import logging
import multiprocessing
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

import httpx

from app.gtfs import load_feeds, unloaded_stops
from app.profiles import DUBLIN, all_stop_ids

REFRESH_AT = time(3, 30)

logger = logging.getLogger(__name__)

# One load at a time: each replaces every timetable table.
LOAD_LOCK = threading.Lock()

# spawn starts a fresh Python, the same way on Linux and Windows. The other
# way, fork, copies the running server, which isn't safe while it has threads.
SPAWN = multiprocessing.get_context("spawn")

FEED_URLS = {
    "GTFS_Dublin_Bus.zip": "https://www.transportforireland.ie/transitData/Data/GTFS_Dublin_Bus.zip",
    "GTFS_LUAS.zip": "https://www.transportforireland.ie/transitData/Data/GTFS_LUAS.zip",
}


def download(client: httpx.Client, url: str, dest: Path) -> None:
    with client.stream("GET", url) as response:
        response.raise_for_status()
        with dest.open("wb") as f:
            for chunk in response.iter_bytes():
                f.write(chunk)


def _same(new: Path, old: Path) -> bool:
    return old.exists() and filecmp.cmp(new, old, shallow=False)


def refresh_feeds(
    conn: sqlite3.Connection,
    client: httpx.Client,
    gtfs_dir: Path,
    force: bool = False,
) -> dict[str, int] | None:
    new_dir = gtfs_dir / "new"
    new_dir.mkdir(parents=True, exist_ok=True)
    new_files = []
    for name, url in FEED_URLS.items():
        download(client, url, new_dir / name)
        new_files.append(new_dir / name)

    with LOAD_LOCK:
        unchanged = all(_same(new, gtfs_dir / new.name) for new in new_files)
        counts = None
        if force or not unchanged:
            counts = load_feeds(conn, new_files, all_stop_ids(conn))

        for new in new_files:
            new.replace(gtfs_dir / new.name)
    return counts


def load_new_stops(conn: sqlite3.Connection, gtfs_dir: Path) -> dict[str, int] | None:
    """Load the timetables again if a profile uses a stop that isn't loaded yet."""
    with LOAD_LOCK:
        stop_ids = all_stop_ids(conn)
        if not unloaded_stops(conn, stop_ids):
            return None
        feeds = [gtfs_dir / name for name in FEED_URLS]
        return load_feeds(conn, feeds, stop_ids)


def run_apart(job: Callable[[], None]) -> bool:
    """Run a timetable job in a process of its own, wait for it to end and
    say whether it worked.

    Python keeps memory it has used, so a load inside the server would leave it
    about 20 MB bigger every time. A child process gives all of it back.
    """
    with LOAD_LOCK:
        child = SPAWN.Process(target=job)
        child.start()
        child.join()
    if child.exitcode != 0:
        name = getattr(job, "__name__", job)
        logger.error("%s stopped with exit code %s", name, child.exitcode)
        return False
    return True


def seconds_until(at: time, now: datetime) -> float:
    target = datetime.combine(now.date(), at, tzinfo=DUBLIN)
    if target <= now:
        target = datetime.combine(now.date() + timedelta(days=1), at, tzinfo=DUBLIN)
    return (target.astimezone(UTC) - now.astimezone(UTC)).total_seconds()


def refresh_nightly(
    stop: threading.Event,
    run: Callable[[], None],
    clock: Callable[[], datetime] = lambda: datetime.now(DUBLIN),
) -> None:
    while not stop.wait(seconds_until(REFRESH_AT, clock())):
        try:
            run()
        except Exception:
            logger.exception("timetable refresh failed, keeping the old one")
