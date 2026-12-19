import logging
import os
import sqlite3
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date, datetime, time
from functools import cache
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.auth import user_for_token
from app.db import DB_PATH, get_db, init_db
from app.frontend import frontend_router
from app.gtfs import Stop, get_stop, search_stops, unknown_stops, unloaded_stops
from app.live import LiveFeed, fetch_trip_updates
from app.notify import send, shortcut_link
from app.planner import Plan, alarm_time, plan
from app.profiles import DUBLIN, Profile, Shift, get_profile, save_profile
from app.refresh import REFRESH_AT, load_new_stops, refresh_feeds, refresh_nightly
from app.schedule import DayPlan, get_days, save_days
from app.watch import Watch, check_watches, rings_at, save_watch, watch_forever

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


GTFS_DIR = os.environ.get("GTFS_DIR")
FRONTEND_DIR = os.environ.get("FRONTEND_DIR")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC")


def refresh_timetables() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        with httpx.Client(timeout=60, follow_redirects=True) as client:
            counts = refresh_feeds(conn, client, Path(GTFS_DIR))
    finally:
        conn.close()
    if counts is None:
        logger.info("timetables unchanged")
    else:
        logger.info("timetables loaded: %s", counts)


def load_new_timetables() -> None:
    if not GTFS_DIR:
        logger.warning("GTFS_DIR is not set: run load-gtfs to load the new stops")
        return
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        counts = load_new_stops(conn, Path(GTFS_DIR))
    except Exception:
        logger.exception("loading timetables for new stops failed")
        return
    finally:
        conn.close()
    if counts is not None:
        logger.info("timetables loaded for new stops: %s", counts)


def replan(conn: sqlite3.Connection, watch: Watch) -> Plan | None:
    profile = get_profile(conn, watch.user_id)
    if profile is None:
        raise LookupError(f"no profile for {watch.user_id}")
    live = get_live()
    trips = live.trips() if live is not None else None
    start = profile.shifts[watch.slot].start_on(watch.day)
    return plan(conn, profile.journeys, start, trips)


def alarm_shortcut(conn: sqlite3.Connection, watch: Watch) -> str | None:
    """A link to the Shortcut that set this alarm, if the profile names it"""
    profile = get_profile(conn, watch.user_id)
    name = profile.shortcuts.get(watch.slot) if profile else None
    return shortcut_link(name) if name else None


def check_alarms() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        with httpx.Client(timeout=10) as client:
            check_watches(
                conn,
                datetime.now(DUBLIN),
                replan=lambda watch: replan(conn, watch),
                notify=lambda title, message, click: send(
                    client, NTFY_TOPIC, title, message, click
                ),
                shortcut=lambda watch: alarm_shortcut(conn, watch),
            )
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    stop = threading.Event()
    if GTFS_DIR:
        threading.Thread(
            target=refresh_nightly,
            args=(stop, refresh_timetables),
            name="gtfs-refresh",
            daemon=True,
        ).start()
        logger.info("timetable refresh scheduled daily at %s", f"{REFRESH_AT:%H:%M}")

    if NTFY_TOPIC:
        threading.Thread(
            target=watch_forever,
            args=(stop, check_alarms),
            name="alarm-watch",
            daemon=True,
        ).start()
        logger.info("watching alarms for changes")
    yield
    stop.set()


app = FastAPI(title="Dublin Bus Alarm", lifespan=lifespan)

Db = Annotated[sqlite3.Connection, Depends(get_db)]

bearer = HTTPBearer(auto_error=False)


def current_user(
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    user_id = user_for_token(db, credentials.credentials) if credentials else None
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="invalid or missing token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


@cache
def get_live() -> LiveFeed | None:
    api_key = os.environ.get("NTA_API_KEY")
    if not api_key:
        return None
    return LiveFeed(lambda: fetch_trip_updates(api_key))


Live = Annotated[LiveFeed | None, Depends(get_live)]


User = Annotated[str, Depends(current_user)]


def current_profile(db: Db, user: User) -> Profile:
    profile = get_profile(db, user)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"no profile for {user}")
    return profile


CurrentProfile = Annotated[Profile, Depends(current_profile)]


class Schedule(BaseModel):
    days: dict[date, DayPlan]


class Trip(BaseModel):
    journey: str
    route: str
    headsign: str
    departs: datetime
    arrives: datetime


class PlanResponse(BaseModel):
    day: date
    slot: Shift
    message: str
    leave_at: time | None = None
    trip: Trip | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/now")
def now() -> dict[str, str]:
    return {"now": datetime.now(DUBLIN).isoformat()}


@app.put("/schedule")
def put_schedule(schedule: Schedule, db: Db, user: User) -> Schedule:
    save_days(db, user, schedule.days)
    return schedule


@app.get("/schedule")
def read_schedule(start: date, end: date, db: Db, user: User) -> Schedule:
    if end < start:
        raise HTTPException(status_code=400, detail="end must not be before start")
    return Schedule(days=get_days(db, user, start, end))


@app.get("/profile")
def read_profile(profile: CurrentProfile) -> Profile:
    return profile


@app.put("/profile")
def put_profile(
    profile: Profile, db: Db, user: User, background: BackgroundTasks
) -> Profile:
    stop_ids = profile.stop_ids()
    unknown = unknown_stops(db, stop_ids)
    if unknown:
        raise HTTPException(
            status_code=422, detail=f"unknown stops: {', '.join(sorted(unknown))}"
        )
    save_profile(db, user, profile)
    if unloaded_stops(db, stop_ids):
        background.add_task(load_new_timetables)
    return profile


@app.get("/stops", dependencies=[Depends(current_user)])
def read_stops(
    q: Annotated[str, Query(min_length=2, max_length=50)], db: Db
) -> list[Stop]:
    return search_stops(db, q)


@app.get("/stops/{stop_id}", dependencies=[Depends(current_user)])
def read_stop(stop_id: str, db: Db) -> Stop:
    stop = get_stop(db, stop_id)
    if stop is None:
        raise HTTPException(status_code=404, detail="unknown stop")
    return stop


@app.get("/plan")
def get_plan(
    slot: Shift,
    db: Db,
    user: User,
    profile: CurrentProfile,
    live: Live,
    day: date | None = None,
    watch: bool = False,
) -> PlanResponse:
    day = day or datetime.now(DUBLIN).date()
    if get_days(db, user, day, day).get(day) != DayPlan(slot):
        return PlanResponse(
            day=day, slot=slot, message=f"No {slot} shift on {day:%a %d %b}"
        )

    trips = live.trips() if live is not None else None
    note = "" if trips is not None else " [timetable only: live data unavailable]"
    start = profile.shifts[slot].start_on(day)
    best = plan(db, profile.journeys, start, trips)
    if best is None:
        return PlanResponse(
            day=day,
            slot=slot,
            message=f"No trip gets you to work by {start:%H:%M}{note}",
        )

    if watch:
        alarm = rings_at(best)
        save_watch(db, Watch(user, day, slot, alarm))
        logger.info("watching %s's %s alarm at %s", user, slot, f"{alarm:%H:%M}")

    trip = best.departure
    return PlanResponse(
        day=day,
        slot=slot,
        message=(
            f"Leave at {best.leave_at:%H:%M} for the {trip.route} "
            f"at {trip.departs:%H:%M} ({best.journey}){note}"
        ),
        leave_at=alarm_time(best.leave_at),
        trip=Trip(
            journey=best.journey,
            route=trip.route,
            headsign=trip.headsign,
            departs=trip.departs,
            arrives=trip.arrives,
        ),
    )


if FRONTEND_DIR:
    app.include_router(frontend_router(FRONTEND_DIR))
