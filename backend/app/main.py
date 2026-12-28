import logging
import os
import sqlite3
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel

from app import deps
from app.auth_routes import router as auth_router
from app.checkins import check_in, check_runs
from app.db import DB_PATH, init_db
from app.deps import Db, ShortcutUser, User, current_user
from app.frontend import frontend_router
from app.gtfs import Stop, get_stop, search_stops, unknown_stops, unloaded_stops
from app.inbound_routes import router as inbound_router
from app.live import LiveFeed, fetch_trip_updates
from app.notify import NotifyError, send, shortcut_link, topic_for
from app.ntfy_routes import router as ntfy_router
from app.planner import Plan, alarm_time, plan
from app.profiles import DUBLIN, Profile, Shift, get_profile, save_profile
from app.refresh import (
    REFRESH_AT,
    load_new_stops,
    refresh_feeds,
    refresh_nightly,
    run_apart,
)
from app.schedule import DayPlan, get_days, get_email_days, plan_for, save_days
from app.uptime import Outage, beat, beat_forever, last_outage, note_start
from app.watch import Watch, check_watches, rings_at, save_watch, watch_forever

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Tapping a warning runs the shared "Bus alarm" Shortcut again to move the
# alarm, so the name must match the one on the phone exactly.
ALARM_SHORTCUT = shortcut_link("Bus alarm")

GTFS_DIR = os.environ.get("GTFS_DIR")
FRONTEND_DIR = os.environ.get("FRONTEND_DIR")


def refresh_timetables() -> None:
    if not GTFS_DIR:
        logger.warning("GTFS_DIR is not set, so there's nowhere to save timetables")
        return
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


def shift_start(
    conn: sqlite3.Connection, user_id: str, profile: Profile, slot: Shift, day: date
) -> datetime:
    """When this shift starts: the email's time if the email gave this day
    this shift, or else the usual time from the profile."""
    emailed = get_email_days(conn, user_id, day, day).get(day)
    if emailed is not None and plan_for(emailed) == DayPlan(slot):
        return datetime.combine(day, emailed, tzinfo=DUBLIN)
    return profile.shifts[slot].start_on(day)


def replan(conn: sqlite3.Connection, watch: Watch) -> Plan | None:
    profile = get_profile(conn, watch.user_id)
    if profile is None:
        raise LookupError(f"no profile for {watch.user_id}")
    live = get_live()
    trips = live.trips() if live is not None else None
    start = shift_start(conn, watch.user_id, profile, watch.slot, watch.day)
    return plan(conn, profile.journeys, start, trips)


def plan_today(conn: sqlite3.Connection, user_id: str, now: datetime) -> Plan | None:
    """Today's plan from the timetable alone. It's worked out every minute
    until the phone asks, so it doesn't fetch the live feed each time."""
    profile = get_profile(conn, user_id)
    day = now.date()
    working = get_days(conn, user_id, day, day).get(day, DayPlan.OFF)
    if profile is None or working == DayPlan.OFF:
        return None
    start = shift_start(conn, user_id, profile, Shift(working), day)
    return plan(conn, profile.journeys, start)


def alert(
    conn: sqlite3.Connection,
    client: httpx.Client,
    user_id: str,
    title: str,
    message: str,
    click: str | None,
) -> None:
    topic = topic_for(conn, user_id)
    if topic is None:
        logger.info("%s has no ntfy topic, so a warning wasn't sent", user_id)
        return
    send(client, topic, title, message, click)


def tell_owner(title: str, message: str) -> None:
    """Send whoever runs the server an alert about the server itself. It's
    news for the morning, not an alarm, so it comes at the normal priority."""
    owner = deps.OWNER_ID
    if owner is None:
        logger.warning("OWNER_ID is not set, so nobody was told: %s", title)
        return
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        topic = topic_for(conn, owner)
    finally:
        conn.close()
    if topic is None:
        logger.warning("the owner has no ntfy topic, so nobody was told: %s", title)
        return
    try:
        with httpx.Client(timeout=10) as client:
            send(client, topic, title, message, priority="default")
    except NotifyError as error:
        logger.warning("couldn't tell the owner: %s", error)


def refresh_or_tell_owner() -> None:
    if not run_apart(refresh_timetables):
        tell_owner(
            "Timetable refresh failed",
            "Last night's timetable download failed, so alarms still use the "
            "old timetable. fly logs will say why.",
        )


def check_alarms() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        now = datetime.now(DUBLIN)
        with httpx.Client(timeout=10) as client:
            check_watches(
                conn,
                now,
                replan=lambda watch: replan(conn, watch),
                notify=lambda watch, title, message, click: alert(
                    conn, client, watch.user_id, title, message, click
                ),
                shortcut=lambda watch: ALARM_SHORTCUT,
            )
            check_runs(
                conn,
                now,
                plan_today=lambda user_id: plan_today(conn, user_id, now),
                notify=lambda user_id, title, message: alert(
                    conn, client, user_id, title, message, ALARM_SHORTCUT
                ),
            )
    finally:
        conn.close()


def note_restart() -> None:
    try:
        conn = sqlite3.connect(DB_PATH)
        try:
            init_db(conn)
            outage = note_start(conn, datetime.now(UTC))
        finally:
            conn.close()
    except Exception:
        # Spotting an outage is an extra: it mustn't stop the server starting.
        logger.exception("couldn't check whether the server was down")
        return
    if outage is not None:
        logger.warning(
            "the server was down from %s to %s",
            outage.started.isoformat(timespec="minutes"),
            outage.ended.isoformat(timespec="minutes"),
        )


def heartbeat() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        beat(conn, datetime.now(UTC))
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    note_restart()
    stop = threading.Event()
    if GTFS_DIR:
        threading.Thread(
            target=refresh_nightly,
            args=(stop, refresh_or_tell_owner),
            name="gtfs-refresh",
            daemon=True,
        ).start()
        logger.info("timetable refresh scheduled daily at %s", f"{REFRESH_AT:%H:%M}")

    threading.Thread(
        target=watch_forever,
        args=(stop, check_alarms),
        name="alarm-watch",
        daemon=True,
    ).start()
    logger.info("watching alarms and checking that phones ask for their plans")

    threading.Thread(
        target=beat_forever, args=(stop, heartbeat), name="heartbeat", daemon=True
    ).start()
    yield
    stop.set()


app = FastAPI(title="Dublin Bus Alarm", lifespan=lifespan)
app.add_middleware(GZipMiddleware)
app.include_router(auth_router)
app.include_router(ntfy_router)
app.include_router(inbound_router)


@cache
def get_live() -> LiveFeed | None:
    api_key = os.environ.get("NTA_API_KEY")
    if not api_key:
        return None
    return LiveFeed(lambda: fetch_trip_updates(api_key))


Live = Annotated[LiveFeed | None, Depends(get_live)]


def get_now() -> datetime:
    return datetime.now(DUBLIN)


# A dependency, so tests can say what time it is.
Now = Annotated[datetime, Depends(get_now)]


def profile_or_404(db: sqlite3.Connection, user: str) -> Profile:
    profile = get_profile(db, user)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"no profile for {user}")
    return profile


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
    slot: Shift | None
    message: str
    leave_at: time | None = None
    trip: Trip | None = None
    # Set when the Shortcut shouldn't show the message. Only true or null:
    # the Shortcut checks "has any value", and null has none.
    quiet: bool | None = None


# The alarm automation runs twice a day, at 05:30 and 12:30. Runs from noon
# on are the afternoon run.
AFTERNOON = time(12, 0)


def speaks(working: DayPlan, now: datetime) -> bool:
    """Whether this run of the automation shows a notification, so there's one
    a day: the morning run speaks for mornings and days off, the afternoon run
    for evenings."""
    afternoon = now.time() >= AFTERNOON
    return afternoon if working == DayPlan.EVENING else not afternoon


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


class Status(BaseModel):
    outage: Outage | None


@app.get("/status")
def read_status(db: Db, now: Now) -> Status:
    """Whether the server was down lately, so the app can say so. Anyone can
    ask: the app does before it knows who's signed in, and it's no secret."""
    return Status(outage=last_outage(db, now))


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
def read_profile(db: Db, user: User) -> Profile:
    return profile_or_404(db, user)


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
        background.add_task(run_apart, load_new_timetables)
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
    db: Db,
    user: ShortcutUser,
    live: Live,
    now: Now,
    slot: Shift | None = None,
    day: date | None = None,
    watch: bool = False,
) -> PlanResponse:
    """When to leave for work. Without a slot it plans the shift in your week
    for that day, so one Shortcut can run for both shifts."""
    profile = profile_or_404(db, user)
    # The phone asked, so its automation ran today.
    check_in(db, user, now.date())
    day = day or now.date()
    working = get_days(db, user, day, day).get(day, DayPlan.OFF)
    # Only the automation leaves out the slot. A quiet answer still sets the
    # alarm: the other run of the day is the one that tells you.
    quiet = True if slot is None and not speaks(working, now) else None
    if slot is None:
        if working == DayPlan.OFF:
            return PlanResponse(
                day=day,
                slot=None,
                message=f"No shift on {day:%a %d %b}",
                quiet=quiet,
            )
        slot = Shift(working)
    elif working != DayPlan(slot):
        return PlanResponse(
            day=day, slot=slot, message=f"No {slot} shift on {day:%a %d %b}"
        )

    # An alarm for a time that's gone would ring tomorrow instead.
    start = shift_start(db, user, profile, slot, day)
    if start <= now:
        return PlanResponse(
            day=day,
            slot=slot,
            message=f"Your {slot} shift started at {start:%H:%M}",
            quiet=quiet,
        )

    trips = live.trips() if live is not None else None
    note = "" if trips is not None else " [timetable only: live data unavailable]"
    best = plan(db, profile.journeys, start, trips)
    if best is None:
        return PlanResponse(
            day=day,
            slot=slot,
            message=f"No trip gets you to work by {start:%H:%M}{note}",
            quiet=quiet,
        )

    trip = best.departure
    alarm = rings_at(best)
    if alarm <= now:
        return PlanResponse(
            day=day,
            slot=slot,
            message=(
                f"Too late for an alarm: you had to leave at {best.leave_at:%H:%M} "
                f"for the {trip.route} at {trip.departs:%H:%M} ({best.journey})"
            ),
            quiet=quiet,
        )

    if watch:
        save_watch(db, Watch(user, day, slot, alarm))
        logger.info("watching %s's %s alarm at %s", user, slot, f"{alarm:%H:%M}")

    return PlanResponse(
        day=day,
        slot=slot,
        message=(
            f"{slot.capitalize()} shift at {start:%H:%M}. Alarm at {alarm:%H:%M} "
            f"for the {trip.route} at {trip.departs:%H:%M} ({best.journey}){note}"
        ),
        leave_at=alarm_time(best.leave_at),
        trip=trip_of(best),
        quiet=quiet,
    )


def trip_of(best: Plan) -> Trip:
    trip = best.departure
    return Trip(
        journey=best.journey,
        route=trip.route,
        headsign=trip.headsign,
        departs=trip.departs,
        arrives=trip.arrives,
    )


MAX_PREVIEW = timedelta(days=13)


class Preview(BaseModel):
    day: date
    slot: Shift
    start: time
    leave_at: time | None = None
    trip: Trip | None = None


@app.get("/plans")
def read_plans(start: date, end: date, db: Db, user: User) -> list[Preview]:
    if end < start:
        raise HTTPException(status_code=400, detail="end must not be before start")
    if end - start > MAX_PREVIEW:
        raise HTTPException(status_code=400, detail="ask for 14 days at most")
    profile = get_profile(db, user)
    if profile is None:
        return []

    previews = []
    for day, working in get_days(db, user, start, end).items():
        if working == DayPlan.OFF:
            continue
        slot = Shift(working)
        shift_at = shift_start(db, user, profile, slot, day)
        best = plan(db, profile.journeys, shift_at)
        previews.append(
            Preview(
                day=day,
                slot=slot,
                start=shift_at.time(),
                leave_at=alarm_time(best.leave_at) if best else None,
                trip=trip_of(best) if best else None,
            )
        )
    return previews


if FRONTEND_DIR:
    app.include_router(frontend_router(FRONTEND_DIR))
