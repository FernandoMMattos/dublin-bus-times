import httpx
import pytest
from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor, TripUpdate

from app.live import LiveFeed, read_feed


class FakeClock:
    def __init__(self, error=None):
        self.now = 0.0

    def __call__(self):
        return self.now


class FakeFetch:
    def __init__(self, error=None):
        self.calls = 0
        self.error = error

    def __call__(self):
        self.calls += 1
        if self.error:
            raise self.error
        return feed_of(update("T1", (5, 300)))


def test_live_feed_returns_the_trips():
    trips = LiveFeed(FakeFetch()).trips()

    assert trips is not None
    assert trips["T1"].delay_at(5) == 300


def test_feed_is_fetched_at_most_once_a_minute():
    clock, fetch = FakeClock(), FakeFetch()
    live = LiveFeed(fetch, clock=clock)

    live.trips()
    clock.now = 59
    live.trips()
    assert fetch.calls == 1

    clock.now = 60
    live.trips()
    assert fetch.calls == 2


def test_a_failing_feed_means_no_live_data():
    live = LiveFeed(FakeFetch(error=httpx.ConnectError("no network")))
    assert live.trips() is None


def test_failures_are_not_retried_within_a_minute():
    fetch = FakeFetch(error=httpx.ConnectError("no network"))
    live = LiveFeed(fetch, clock=FakeClock())

    live.trips()
    live.trips()

    assert fetch.calls == 1


NOW = 1_800_000_000


def update(trip_id, *stops, cancelled=False, age=0):
    trip_update = TripUpdate()
    trip_update.trip.trip_id = trip_id
    if cancelled:
        trip_update.trip.schedule_relationship = TripDescriptor.CANCELED
    trip_update.timestamp = NOW - age
    for sequence, delay in stops:
        stop = trip_update.stop_time_update.add(stop_sequence=sequence)
        if delay is not None:
            stop.arrival.delay = delay
    return trip_update


def feed_of(*updates):
    feed = FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    feed.header.timestamp = NOW
    for number, trip_update in enumerate(updates):
        feed.entity.add(id=str(number)).trip_update.CopyFrom(trip_update)
    return feed


def live_trip(*stops, **kwargs):
    return read_feed(feed_of(update("T1", *stops, **kwargs)))["T1"]


def test_delay_At_a_listed_stop():
    assert live_trip((5, 300)).delay_at(5) == 300


def test_delay_carries_forward_to_later_stops():
    trip = live_trip((5, 300), (9, 600))

    assert trip.delay_at(7) == 300
    assert trip.delay_at(12) == 600


def test_no_delay_before_the_first_update():
    assert live_trip((5, 300)).delay_at(3) == 0


def test_stops_are_sorted_by_sequence():
    assert live_trip((9, 600), (5, 300)).delay_at(7) == 300


def test_stops_without_a_delay_are_skipped():
    assert live_trip((5, 300), (7, None)).delay_at(7) == 300


@pytest.mark.parametrize(
    "delay, expected",
    [
        pytest.param(-1, 0, id="placeholder"),
        pytest.param(59, 0, id="under-a-minute-late"),
        pytest.param(60, 60, id="a-minute-late"),
        pytest.param(-60, -60, id="a-minute-early"),
    ],
)
def test_delays_under_a_minute_are_noise(delay, expected):
    assert live_trip((5, delay)).delay_at(5) == expected


def test_cancelled_trips_are_flagged():
    assert live_trip(cancelled=True).cancelled
    assert not live_trip().cancelled


@pytest.mark.parametrize(
    "age, kept",
    [
        pytest.param(0, True, id="fresh"),
        pytest.param(600, True, id="ten-minutes"),
        pytest.param(601, False, id="stale"),
    ],
)
def test_stale_updates_are_ignored(age, kept):
    trips = read_feed(feed_of(update("T1", (5, 300), age=age)))
    assert ("T1" in trips) == kept
