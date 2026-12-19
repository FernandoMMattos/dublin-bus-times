from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.deps import SESSION_COOKIE, Db, User, session_cookie
from app.sessions import end_session

router = APIRouter(prefix="/auth", tags=["auth"])


class Me(BaseModel):
    user: str


@router.get("/me")
def read_me(user: User) -> Me:
    return Me(user=user)


@router.post("/sign-out", status_code=204)
def sign_out(
    db: Db, response: Response, session: Annotated[str | None, Depends(session_cookie)]
) -> None:
    if session:
        end_session(db, session)
    response.delete_cookie(
        SESSION_COOKIE, secure=True, httponly=True, samesite="strict"
    )
