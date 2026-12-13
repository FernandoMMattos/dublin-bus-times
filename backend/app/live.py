import httpx
from google.transit.gtfs_realtime_pb2 import FeedMessage

TRIP_UPDATES_URL = "https://api.nationaltransport.ie/gtfsr/v2/TripUpdates"


def fetch_trip_updates(api_key: str) -> FeedMessage:
    response = httpx.get(TRIP_UPDATES_URL, headers={"x-api-key": api_key}, timeout=10)
    response.raise_for_status()
    feed = FeedMessage()
    feed.ParseFromString(response.content)
    return feed
