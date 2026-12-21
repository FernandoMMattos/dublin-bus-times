import argparse
import os
import sqlite3
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx
from google.transit.gtfs_realtime_pb2 import FeedMessage, TripDescriptor

from app.auth import create_user, reset_token, user_exists
from app.db import DB_PATH, init_db
from app.gtfs import NoTripsError, find_stops, load_feeds
from app.invites import INVITE_LENGTH, create_invite
from app.live import fetch_trip_updates
from app.notify import save_topic, send_test, shortcut_link, topic_for
from app.passkeys import APP_ORIGIN
from app.profiles import (
    DUBLIN,
    Profile,
    all_stop_ids,
    get_profile,
    load_profile,
    save_profile,
)
from app.refresh import refresh_feeds


def show_counts(counts: dict[str, int]) -> None:
    for feed, trips in counts.items():
        print(f"{feed}: {trips} trips")


def show_token(user_id: str, token: str) -> None:
    print(f"Token for {user_id} (shown only once, save it now):")
    print(token)


def show_live(conn: sqlite3.Connection, profile: Profile, feed: FeedMessage) -> None:
    feed_of = {}
    for (trip_id,) in conn.execute("SELECT trip_id FROM gtfs_trips"):
        feed_name, _, raw_id = trip_id.partition(":")
        feed_of[raw_id] = feed_name

    sent = datetime.fromtimestamp(feed.header.timestamp, DUBLIN)
    print(f"{len(feed.entity)} trips in the feed, sent at {sent:%H:%M:%S}")
    ours = [e.trip_update for e in feed.entity if e.trip_update.trip.trip_id in feed_of]
    print(
        f"{len(ours)} of them serve your stops:",
        dict(Counter(feed_of[update.trip.trip_id] for update in ours)),
    )

    stops = profile.stop_ids()
    for feed_name in sorted({feed_of[u.trip.trip_id] for u in ours}):
        print(f"\n===== {feed_name} =====")
        newest = [u for u in ours if feed_of[u.trip.trip_id] == feed_name][-5:]
        for update in newest:
            trip = update.trip
            status = TripDescriptor.ScheduleRelationship.Name(
                trip.schedule_relationship
            )
            if update.HasField("timestamp"):
                age = f"updated {(feed.header.timestamp - update.timestamp) // 60} min ago"
            else:
                age = "no timestamp"
            print(
                f"\n{trip.trip_id} starts {trip.start_date} {trip.start_time} {status}, {age}"
            )
            for stop in update.stop_time_update:
                delay = stop.arrival.delay if stop.HasField("arrival") else "-"
                mark = "  <- your stop" if stop.stop_id in stops else ""
                print(
                    f"  #{stop.stop_sequence:>3} {stop.stop_id:<14} delay {delay}{mark}"
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Dublin Bus Alarm admin")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="create a user, print their token")
    create.add_argument("user_id")

    invite = commands.add_parser(
        "invite", help="print a one-time link to add a passkey (makes the user if new)"
    )
    invite.add_argument("user_id")

    reset = commands.add_parser("reset-token", help="replace a user's token")
    reset.add_argument("user_id")

    find = commands.add_parser(
        "find-stop", help="search a GTFS feed by stop number or name"
    )
    find.add_argument("feed", type=Path)
    find.add_argument("query")

    imported = commands.add_parser(
        "import-profile", help="save a profile from a YAML file for a user"
    )
    imported.add_argument("user_id")
    imported.add_argument("profile", type=Path)

    load = commands.add_parser(
        "load-gtfs", help="load timetables for the stops in everyone's profile"
    )
    load.add_argument("feeds", type=Path, nargs="+")

    live = commands.add_parser(
        "live", help="peek at live updates for a profile's trips"
    )
    live.add_argument("user_id")

    refresh = commands.add_parser(
        "refresh-gtfs", help="download the latest timetables and load them if changed"
    )
    refresh.add_argument("gtfs_dir", type=Path)
    refresh.add_argument("--force", action="store_true", help="load even if unchanged")

    notify = commands.add_parser(
        "notify-test", help="send a test notification to a user's phone"
    )
    notify.add_argument("user_id")
    notify.add_argument("--shortcut", help="run this Shortcut when it's tapped")

    topic = commands.add_parser(
        "import-topic", help="give a user the ntfy topic in NTFY_TOPIC (not printed)"
    )
    topic.add_argument("user_id")

    args = parser.parse_args()

    if args.command == "find-stop":
        for stop in find_stops(args.feed, args.query):
            print(f"{stop.code:>6} {stop.id:<16} {stop.name}")
        return

    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        if args.command == "create-user":
            try:
                token = create_user(conn, args.user_id)
            except sqlite3.IntegrityError:
                parser.exit(1, f"User '{args.user_id}' already exisits.\n")
            show_token(args.user_id, token)
        elif args.command == "invite":
            if not user_exists(conn, args.user_id):
                create_user(conn, args.user_id)
                print(f"Created the user {args.user_id}.")
            token = create_invite(conn, args.user_id, datetime.now(UTC))
            print(
                f"Invite link for {args.user_id}, works once within "
                f"{INVITE_LENGTH.days} days:"
            )
            print(f"{APP_ORIGIN}/#invite={token}")
        elif args.command == "reset-token":
            token = reset_token(conn, args.user_id)
            if token is None:
                parser.exit(1, f"No user called '{args.user_id}'.\n")
            show_token(args.user_id, token)
        elif args.command == "notify-test":
            topic = topic_for(conn, args.user_id)
            if topic is None:
                parser.exit(
                    1,
                    f"No ntfy topic for '{args.user_id}'. "
                    "Make one on the Account tab.\n",
                )
            with httpx.Client(timeout=10) as client:
                click = shortcut_link(args.shortcut) if args.shortcut else None
                send_test(client, topic, click)
            print("Sent. Check your phone.")
        elif args.command == "import-topic":
            topic = os.environ.get("NTFY_TOPIC")
            if not topic:
                parser.exit(1, "NTFY_TOPIC is not set.\n")
            if not user_exists(conn, args.user_id):
                parser.exit(1, f"No user called '{args.user_id}'.\n")
            save_topic(conn, args.user_id, topic)
            print(f"Saved the topic from NTFY_TOPIC for {args.user_id}.")
        elif args.command == "import-profile":
            if not user_exists(conn, args.user_id):
                parser.exit(
                    1, f"No user called '{args.user_id}'. Run create-user first.\n"
                )
            save_profile(conn, args.user_id, load_profile(args.profile))
            print(f"Saved the profile for {args.user_id}.")
        elif args.command == "load-gtfs":
            try:
                counts = load_feeds(conn, args.feeds, all_stop_ids(conn))
            except NoTripsError:
                parser.exit(
                    1,
                    "No trips found, old timetable kept. Check the stop IDs in the profiles.\n",
                )
            show_counts(counts)
        elif args.command == "refresh-gtfs":
            try:
                with httpx.Client(timeout=60, follow_redirects=True) as client:
                    counts = refresh_feeds(
                        conn, client, args.gtfs_dir, force=args.force
                    )
            except NoTripsError:
                parser.exit(
                    1,
                    "No trips found, old timetable kept. Check the stop IDs in the profiles.\n",
                )
            if counts is None:
                print("Timetables unchanged, nothing to load.")
            else:
                show_counts(counts)
        elif args.command == "live":
            api_key = os.environ.get("NTA_API_KEY")
            if not api_key:
                parser.exit(
                    1,
                    "NTA_API_KEY is not set. Run with: uv run --env-file .env python -m app.cli live me\n",
                )
            profile = get_profile(conn, args.user_id)
            if profile is None:
                parser.exit(1, f"No profile for '{args.user_id}'.\n")
            show_live(conn, profile, fetch_trip_updates(api_key))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
