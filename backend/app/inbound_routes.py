import logging
import os
import secrets
import sqlite3
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.deps import Db
from app.inbound import gmail_code_in, save_gmail_code, save_result, user_for_address
from app.notify import NotifyError, send, topic_for
from app.schedule import save_email_days
from app.schedule_email import UnreadableEmail, read_schedule_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/inbound", tags=["schedule email"])

INBOUND_SECRET = os.environ.get("INBOUND_SECRET")

SCHEDULE_FROM = "no-reply@bizimply.com"
GMAIL_FROM = "forwarding-noreply@google.com"


def from_cloudmailin(authorization: Annotated[str | None, Header()] = None) -> None:
    expected = f"Bearer {INBOUND_SECRET}"
    # compare_digest takes as long for a near miss as for a wild guess, so the
    # time it takes doesn't give the secret away a letter at a time.
    if not INBOUND_SECRET or not secrets.compare_digest(authorization or "", expected):
        raise HTTPException(status_code=401, detail="not from CloudMailin")


class Envelope(BaseModel):
    to: str


class Headers(BaseModel):
    sender: str = Field(alias="from")
    subject: str = ""


class Email(BaseModel):
    """The parts we use of CloudMailin's JSON (Normalized) format"""

    envelope: Envelope
    headers: Headers
    plain: str | None = None


@router.post("/email", status_code=204, dependencies=[Depends(from_cloudmailin)])
def receive_email(email: Email, db: Db) -> None:
    """An email forwarded to someone's schedule address."""
    user = user_for_address(db, email.envelope.to)
    if user is None:
        raise HTTPException(status_code=404, detail="unknown address")

    sender = email.headers.sender.lower()
    if GMAIL_FROM in sender and (code := gmail_code_in(email.headers.subject)):
        save_gmail_code(db, user, code)
        logger.info("%s got a Gmail forwarding code", user)
    elif SCHEDULE_FROM in sender:
        read_schedule(db, user, email.plain or "")
    else:
        logger.info("%s got an email that isn't a schedule", user)


def read_schedule(db: sqlite3.Connection, user: str, text: str) -> None:
    try:
        starts = read_schedule_email(text)
    except UnreadableEmail as error:
        logger.warning("%s's schedule email couldn't be read: %s", user, error)
        save_result(db, user, datetime.now(UTC), None)
        tell(db, user, "Couldn't read this week's email. Set your week by hand.")
        return

    changed = save_email_days(db, user, starts)
    save_result(db, user, datetime.now(UTC), len(changed))
    logger.info("%s's schedule email changed %d days", user, len(changed))
    if changed:
        days = "1 day" if len(changed) == 1 else f"{len(changed)} days"
        tell(db, user, f"Your week was updated: {days} changed.")


def tell(db: sqlite3.Connection, user: str, message: str) -> None:
    """Send an ntfy alert if they have notifications on. If ntfy is down, the
    email has still been read, so log it and carry on."""
    topic = topic_for(db, user)
    if topic is None:
        return
    try:
        with httpx.Client(timeout=10) as client:
            send(client, topic, "Schedule email", message)
    except NotifyError as error:
        logger.warning("schedule email alert for %s failed: %s", user, error)
