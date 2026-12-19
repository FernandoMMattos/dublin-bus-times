import sqlite3
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from app.auth import user_for_token
from app.db import get_db
from app.sessions import user_for_session

SESSION_COOKIE = "session"

Db = Annotated[sqlite3.Connection, Depends(get_db)]

session_cookie = APIKeyCookie(name=SESSION_COOKIE, auto_error=False)
bearer = HTTPBearer(auto_error=False)


def current_user(
    db: Db,
    session: Annotated[str | None, Depends(session_cookie)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    user_id = None
    if session:
        user_id = user_for_session(db, session, datetime.now(UTC))
    if user_id is None and credentials:
        user_id = user_for_token(db, credentials.credentials)
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail="invalid or missing token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


User = Annotated[str, Depends(current_user)]
