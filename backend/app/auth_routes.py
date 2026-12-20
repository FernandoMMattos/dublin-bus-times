import logging
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app import passkeys
from app.auth import delete_user, reset_token
from app.deps import SESSION_COOKIE, Db, User, session_cookie
from app.invites import invited_user, use_invite
from app.passkeys import PasskeyError
from app.sessions import create_session, end_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_MAX_AGE = 400 * 24 * 60 * 60

BAD_INVITE = "This invite link has expired or was already used. Ask for a new one."
BAD_PASSKEY = "That passkey didn't work. Try again."


class Me(BaseModel):
    user: str


class Challenge(BaseModel):
    challenge_id: str
    options: dict[str, Any]


class InviteBody(BaseModel):
    invite: str


class RegisterBody(BaseModel):
    invite: str
    challenge_id: str
    credential: dict[str, Any]


class SignInBody(BaseModel):
    challenge_id: str
    credential: dict[str, Any]


class ShortcutKey(BaseModel):
    key: str


def start_session(response: Response, db: Db, user_id: str) -> Me:
    token = create_session(db, user_id, datetime.now(UTC))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=COOKIE_MAX_AGE,
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return Me(user=user_id)


def forget_serssion_cookie(response: Response) -> None:
    """Delete my account and everything saved for it, then sign out."""
    response.delete_cookie(
        SESSION_COOKIE, secure=True, httponly=True, samesite="strict"
    )


def invited(db: Db, invite: str) -> str:
    user_id = invited_user(db, invite, datetime.now(UTC))
    if user_id is None:
        raise HTTPException(status_code=400, detail=BAD_INVITE)
    return user_id


@router.get("/me")
def read_me(user: User) -> Me:
    return Me(user=user)


@router.delete("/me", status_code=204)
def delete_me(db: Db, user: User, response: Response) -> None:
    """Delete my account and everything saved for it, then sign out."""
    delete_user(db, user)
    logger.info("deleted the account %s", user)
    forget_serssion_cookie(response)


@router.post("/shortcut-key")
def new_shortcut_key(db: Db, user: User) -> ShortcutKey:
    """A new key for my alarm Shortcut. The old key stops working."""
    key = reset_token(db, user)
    logger.info("%s made a new Shortcut key", user)
    return ShortcutKey(key=key)


@router.post("/register/options")
def register_options(body: InviteBody, db: Db) -> Challenge:
    """Step 1 of an invite: what the phone needs to make a passkey."""
    user_id = invited(db, body.invite)
    challenge_id, options = passkeys.registration_options(
        db, user_id, datetime.now(UTC)
    )
    return Challenge(challenge_id=challenge_id, options=options)


@router.post("/register")
def register(body: RegisterBody, db: Db, response: Response) -> Me:
    """Step 2 of an invite: save the new passkey and sign in."""
    user_id = invited(db, body.invite)
    try:
        passkeys.register(
            db, user_id, body.challenge_id, body.credential, datetime.now(UTC)
        )
    except PasskeyError as error:
        logger.info("passkey not added for %s: %s", user_id, error)
        raise HTTPException(status_code=400, detail=BAD_PASSKEY) from error
    use_invite(db, body.invite)
    logger.info("%s added a passkey", user_id)
    return start_session(response, db, user_id)


@router.post("/sign-in/options")
def sign_in_options(db: Db) -> Challenge:
    """Step 1 of signing in: a challenge for the phone to sign."""
    challenge_id, options = passkeys.sign_in_options(db, datetime.now(UTC))
    return Challenge(challenge_id=challenge_id, options=options)


@router.post("/sign-in")
def sign_in(body: SignInBody, db: Db, response: Response) -> Me:
    """Step 2 of signing in: check the signed challenge and sign in."""
    try:
        user_id = passkeys.sign_in(
            db, body.challenge_id, body.credential, datetime.now(UTC)
        )
    except PasskeyError as error:
        logger.info("passkey sign-in failed: %s", error)
        raise HTTPException(status_code=400, detail=BAD_PASSKEY) from error
    return start_session(response, db, user_id)


@router.post("/sign-out", status_code=204)
def sign_out(
    db: Db, response: Response, session: Annotated[str | None, Depends(session_cookie)]
) -> None:
    if session:
        end_session(db, session)
    forget_serssion_cookie(response)
