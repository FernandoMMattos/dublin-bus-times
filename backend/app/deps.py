import os
import sqlite3
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from app.auth import user_for_token
from app.db import get_db
from app.sessions import user_for_session

SESSION_COOKIE = "session"

OWNER_ID = os.environ.get("OWNER_ID")

Db = Annotated[sqlite3.Connection, Depends(get_db)]

session_cookie = APIKeyCookie(name=SESSION_COOKIE, auto_error=False)
bearer = HTTPBearer(auto_error=False)


def signed_in_user(
    db: Db,
    session: Annotated[str | None, Depends(session_cookie)],
) -> str | None:
    """Who is using the web app, from the session cookie their passkey got."""
    return user_for_session(db, session, datetime.now(UTC)) if session else None


def current_user(
    user_id: Annotated[str | None, Depends(signed_in_user)],
) -> str:
    """Like signed_in_user, but nobody signed in is an error."""
    if user_id is None:
        raise HTTPException(status_code=401, detail="not signed in")
    return user_id


def shortcut_user(
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    """Whose alarm Shortcut is asking, from its key. Only /plan takes the key,
    so a key copied off a phone can't read or change anyone's trips."""
    user_id = user_for_token(db, credentials.credentials) if credentials else None
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="invalid or missing key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


User = Annotated[str, Depends(current_user)]
ShortcutUser = Annotated[str, Depends(shortcut_user)]


def is_owner(user_id: str) -> bool:
    return user_id == OWNER_ID


def owner_user(user: User) -> str:
    if not is_owner(user):
        raise HTTPException(status_code=403, detail="only the owner can do this")
    return user


Owner = Annotated[str, Depends(owner_user)]
