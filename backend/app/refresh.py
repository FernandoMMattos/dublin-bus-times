import filecmp
import logging
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from pathlib import Path

import httpx

from app.gtfs import load_feeds
from app.profiles import DUBLIN, load_profile

REFRESH_AT = time(3, 30)

logger = logging.getLogger(__name__)

FEED_URLS = {
    "GTFS_Dublin_Bus.zip": "https://www.transportforireland.ie/transitData/Data/GTFS_Dublin_Bus.zip",
    "GTFS_LUAS.zip": "https://www.transportforireland.ie/transitData/Data/GTFS_LUAS.zip",
}


def all_stop_ids(profiles_dir: Path) -> set[str]:
    return {
        stop
        for path in profiles_dir.glob("*.yaml")
        for stop in load_profile(path).stop_ids()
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
    profiles_dir: Path,
    gtfs_dir: Path,
    force: bool = False,
) -> dict[str, int] | None:
    new_dir = gtfs_dir / "new"
    new_dir.mkdir(parents=True, exist_ok=True)
    new_files = []
    for name, url in FEED_URLS.items():
        download(client, url, new_dir / name)
        new_files.append(new_dir / name)

    unchanged = all(_same(new, gtfs_dir / new.name) for new in new_files)
    counts = None
    if force or not unchanged:
        counts = load_feeds(conn, new_files, all_stop_ids(profiles_dir))

    for new in new_files:
        new.replace(gtfs_dir / new.name)
    return counts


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
