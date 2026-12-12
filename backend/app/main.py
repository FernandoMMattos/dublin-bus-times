import sqlite3
from datetime import date, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app.db import get_db
from app.profiles import DUBLIN
from app.schedule import DayPlan, get_days, save_days

USER_ID = "me"

app = FastAPI(title="Dublin Bus Alarm")

Db = Annotated[sqlite3.Connection, Depends(get_db)]


class Schedule(BaseModel):
    days: dict[date, DayPlan]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/now")
def now() -> dict[str, str]:
    return {"now": datetime.now(DUBLIN).isoformat()}


@app.put("/schedule")
def put_schedule(schedule: Schedule, db: Db) -> Schedule:
    save_days(db, USER_ID, schedule.days)
    return schedule


@app.get("/schedule")
def read_schedule(start: date, end: date, db: Db) -> Schedule:
    if end < start:
        raise HTTPException(status_code=400, detail="end must not be before start")
    return Schedule(days=get_days(db, USER_ID, start, end))
