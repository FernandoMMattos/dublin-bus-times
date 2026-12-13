import argparse
import sqlite3
from pathlib import Path

from app.auth import create_user, reset_token
from app.db import DB_PATH, init_db
from app.gtfs import find_stops, load_feeds
from app.profiles import load_profile


def show_token(user_id: str, token: str) -> None:
    print(f"Token for {user_id} (shown only once, save it now):")
    print(token)


def main() -> None:
    parser = argparse.ArgumentParser(description="Dublin Bus Alarm admin")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="create a user, print their token")
    create.add_argument("user_id")

    reset = commands.add_parser("reset-token", help="replace a user's token")
    reset.add_argument("user_id")

    find = commands.add_parser(
        "find-stop", help="search a GTFS feed by stop number or name"
    )
    find.add_argument("feed", type=Path)
    find.add_argument("query")

    load = commands.add_parser(
        "load-gtfs", help="load timetables for a profiles's stops"
    )
    load.add_argument("profile", type=Path)
    load.add_argument("feeds", type=Path, nargs="+")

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
        elif args.command == "reset-token":
            token = reset_token(conn, args.user_id)
            if token is None:
                parser.exit(1, f"No user called '{args.user_id}'.\n")
            show_token(args.user_id, token)
        elif args.command == "load-gtfs":
            profile = load_profile(args.profile)
            counts = load_feeds(conn, args.feeds, profile.stop_ids())
            for feed, trips in counts.items():
                print(f"{feed}: {trips} trips")
            if not any(counts.values()):
                parser.exit(1, "No trips found. Are your profile's stops stops_ids?\n")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
