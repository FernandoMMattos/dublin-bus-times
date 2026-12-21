import logging

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.deps import Db, User
from app.notify import NotifyError, new_topic, send_test, topic_for

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ntfy", tags=["notifications"])

NO_TOPIC = "Turn on notifications first."
NTFY_DOWN = "Couldn't reach ntfy. Try again."


class Topic(BaseModel):
    topic: str | None


@router.get("/topic")
def read_topic(db: Db, user: User) -> Topic:
    return Topic(topic=topic_for(db, user))


@router.post("/topic")
def make_topic(db: Db, user: User) -> Topic:
    """A new topic for my alerts. The old one stops getting them."""
    topic = new_topic(db, user)
    logger.info("%s made a new ntfy topic", user)
    return Topic(topic=topic)


@router.post("/test", status_code=204)
def send_test_alert(db: Db, user: User) -> None:
    """Send a test alert, to check the phone is subscribed."""
    topic = topic_for(db, user)
    if topic is None:
        raise HTTPException(status_code=404, detail=NO_TOPIC)
    try:
        with httpx.Client(timeout=10) as client:
            send_test(client, topic)
    except NotifyError as error:
        logger.warning("test alert for %s failed: %s", user, error)
        raise HTTPException(status_code=502, detail=NTFY_DOWN) from error
