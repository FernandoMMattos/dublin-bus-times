from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI

app = FastAPI(title="Dublin Bus Alarm")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/now")
def now() -> dict[str, str]:
    return {"now": datetime.now(ZoneInfo("Europe/Dublin")).isoformat()}
