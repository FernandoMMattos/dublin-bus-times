import sqlite3
from datetime import date, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.auth import user_for_token
from app.db import get_db
from app.profiles import DUBLIN
from app.schedule import DayPlan, get_days, save_days

app = FastAPI(title="Dublin Bus Alarm")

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


User = Annotated[str, Depends(current_user)]


class Schedule(BaseModel):
    days: dict[date, DayPlan]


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
