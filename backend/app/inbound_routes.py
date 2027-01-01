import logging
import os
import secrets
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.deps import Db, User
from app.inbound import (
    address_with,
    email_status,
    gmail_code_in,
    new_email_key,
    save_gmail_code,
    save_result,
    user_for_address,
)
from app.notify import NotifyError, send, topic_for
from app.schedule import save_email_days
from app.schedule_email import UnreadableEmail, read_schedule_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/inbound", tags=["schedule email"])

# CloudMailin sends this in an Authorization header, so nobody else can post
# emails here. Set it in both places: fly secrets set, and on CloudMailin.
INBOUND_SECRET = os.environ.get("INBOUND_SECRET")

# The base CloudMailin address, like abc123@cloudmailin.net, that everyone's
# address is made from. A Fly secret, so it isn't in the public repo.
INBOUND_ADDRESS = os.environ.get("INBOUND_ADDRESS")

SCHEDULE_FROM = "no-reply@bizimply.com"
GMAIL_FROM = "forwarding-noreply@google.com"

NOT_SET_UP = "Schedule emails aren't set up on this server yet."


def from_cloudmailin(authorization: Annotated[str | None, Header()] = None) -> None:
    expected = f"Bearer {INBOUND_SECRET}"
    # compare_digest takes as long for a near miss as for a wild guess, so the
    # time it takes doesn't give the secret away a letter at a time.
    if not INBOUND_SECRET or not secrets.compare_digest(authorization or "", expected):
        raise HTTPException(status_code=401, detail="not from CloudMailin")


class Envelope(BaseModel):
    to: str


class Headers(BaseModel):
    # from is a Python keyword, so the field has another name.
    sender: str = Field(alias="from")
    subject: str = ""


class Email(BaseModel):
    """The parts we use of CloudMailin's JSON (Normalized) format."""

    envelope: Envelope
    headers: Headers
    plain: str | None = None
    html: str | None = None


@router.post("/email", status_code=204, dependencies=[Depends(from_cloudmailin)])
def receive_email(email: Email, db: Db) -> None:
    """An email forwarded to someone's schedule address."""
    user = user_for_address(db, email.envelope.to)
    if user is None:
        # A 4xx bounces it, so whoever sent it hears the address is wrong.
        raise HTTPException(status_code=404, detail="unknown address")

    sender = email.headers.sender.lower()
    if GMAIL_FROM in sender:
        body = email.plain or email.html or ""
        if code := gmail_code_in(email.headers.subject, body):
            save_gmail_code(db, user, code)
            logger.info("%s got a Gmail forwarding code", user)
        else:
            logger.warning("%s got an email from Gmail with no code in it", user)
    elif SCHEDULE_FROM in sender:
        read_schedule(db, user, email.plain or "")
    else:
        # Still a 2xx: a bounce would go back to Gmail, which could stop
        # forwarding. Nothing from the email is kept.
        logger.info("%s got an email that isn't a schedule", user)


def read_schedule(db: sqlite3.Connection, user: str, text: str) -> None:
    try:
        starts = read_schedule_email(text)
    except UnreadableEmail as error:
        # The error says which part, never the email's text: it has a name in it.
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


# The Account tab


class AddressStatus(BaseModel):
    has_address: bool
    gmail_code: str | None = None
    last_email_at: datetime | None = None
    days_changed: int | None = None


class NewAddress(BaseModel):
    address: str


@router.get("/address")
def read_address_status(db: Db, user: User) -> AddressStatus:
    """What has come to my schedule address. The address itself is only
    shown once, when it's made: only its key's hash is saved."""
    status = email_status(db, user)
    if status is None:
        return AddressStatus(has_address=False)
    return AddressStatus(has_address=True, **asdict(status))


@router.post("/address")
def make_address(db: Db, user: User) -> NewAddress:
    """A new schedule address for me. The old one stops working."""
    # Checked before making the key, so we don't make one we can't show.
    if not INBOUND_ADDRESS:
        raise HTTPException(status_code=503, detail=NOT_SET_UP)
    key = new_email_key(db, user)
    logger.info("%s made a new schedule email address", user)
    return NewAddress(address=address_with(INBOUND_ADDRESS, key))
