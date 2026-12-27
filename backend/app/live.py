import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor, TripUpdate

TRIP_UPDATES_URL = "https://api.nationaltransport.ie/gtfsr/v2/TripUpdates"
MAX_AGE = 10 * 60
NOISE = 60
CACHE_SECONDS = 60

logger = logging.getLogger(__name__)


def fetch_trip_updates(api_key: str) -> FeedMessage:
    response = httpx.get(TRIP_UPDATES_URL, headers={"x-api-key": api_key}, timeout=10)
    response.raise_for_status()
    feed = FeedMessage()
    feed.ParseFromString(response.content)
    return feed


@dataclass(frozen=True)
class LiveTrip:
    cancelled: bool
    delays: tuple[tuple[int, int], ...]

    def delay_at(self, sequence: int) -> int:
        delay = 0
        for stop_sequence, stop_delay in self.delays:
            if stop_sequence > sequence:
                break
            delay = stop_delay
        return delay if abs(delay) >= NOISE else 0


def read_feed(feed: FeedMessage) -> dict[str, LiveTrip]:
    trips = {}
    for entity in feed.entity:
        if not entity.HasField("trip_update"):
            continue
        update = entity.trip_update
        if (
            update.HasField("timestamp")
            and feed.header.timestamp - update.timestamp > MAX_AGE
        ):
            continue
        delays = []
        for stop in update.stop_time_update:
            delay = _delay(stop)
            if delay is not None:
                delays.append((stop.stop_sequence, delay))
        trips[update.trip.trip_id] = LiveTrip(
            cancelled=update.trip.schedule_relationship == TripDescriptor.CANCELED,
            delays=tuple(sorted(delays)),
        )
    return trips


def _delay(stop: TripUpdate.StopTimeUpdate) -> int | None:
    for event in (stop.arrival, stop.departure):
        if event.HasField("delay"):
            return event.delay
    return None


class LiveFeed:
    def __init__(
        self,
        fetch: Callable[[], FeedMessage],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._clock = clock
        self._lock = threading.Lock()
        self._checked_at: float | None = None
        self._trips: dict[str, LiveTrip] | None = None

    def trips(self) -> dict[str, LiveTrip] | None:
        with self._lock:
            now = self._clock()
            if self._checked_at is None or now - self._checked_at >= CACHE_SECONDS:
                self._checked_at = now
                try:
                    self._trips = read_feed(self._fetch())
                except Exception:
                    logger.exception("live feed unavailable, using the timetable")
                    self._trips = None
            return self._trips
