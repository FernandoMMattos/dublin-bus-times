import logging
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from app import passkeys
from app.auth import create_user, delete_user, reset_token, user_exists
from app.deps import (
    SESSION_COOKIE,
    Db,
    Owner,
    User,
    is_owner,
    session_cookie,
    signed_in_user,
)
from app.invites import create_invite, invite_link, invited_user, use_invite
from app.names import name_for, save_name
from app.passkeys import PasskeyError
from app.sessions import create_session, end_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_MAX_AGE = 400 * 24 * 60 * 60

BAD_INVITE = "This invite link has expired or was already used. Ask for a new one."
BAD_PASSKEY = "That passkey didn't work. Try again."


class Me(BaseModel):
    user: str
    name: str | None
    owner: bool


class NameBody(BaseModel):
    # Spaces at either end are dropped before the length is checked.
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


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


class InviteRequest(BaseModel):
    user_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,30}$")]
    new_phone: bool = False


class Invite(BaseModel):
    user_id: str
    link: str


def me(db: Db, user_id: str) -> Me:
    return Me(user=user_id, name=name_for(db, user_id), owner=is_owner(user_id))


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
    return me(db, user_id)


def forget_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, secure=True, httponly=True, samesite="strict"
    )


def invited(db: Db, invite: str) -> str:
    user_id = invited_user(db, invite, datetime.now(UTC))
    if user_id is None:
        raise HTTPException(status_code=400, detail=BAD_INVITE)
    return user_id


@router.get("/me")
def read_me(db: Db, user: User) -> Me:
    return me(db, user)


@router.get("/session")
def read_session(
    db: Db, user: Annotated[str | None, Depends(signed_in_user)]
) -> Me | None:
    """Who is signed in, or null. The app asks every time it opens, so being
    signed out is a normal answer here, not a 401 error."""
    return None if user is None else me(db, user)


@router.put("/me/name")
def change_name(body: NameBody, db: Db, user: User) -> Me:
    save_name(db, user, body.name or None)
    logger.info("%s changed their name", user)
    return me(db, user)


@router.delete("/me", status_code=204)
def delete_me(db: Db, user: User, response: Response) -> None:
    """Delete my account and everything saved for it, then sign out."""
    delete_user(db, user)
    logger.info("deleted the account %s", user)
    forget_session_cookie(response)


@router.post("/shortcut-key")
def new_shortcut_key(db: Db, user: User) -> ShortcutKey:
    """A new key for my alarm Shortcut. The old key stops working."""
    key = reset_token(db, user)
    if key is None:
        raise HTTPException(status_code=401, detail="not signed in")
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


@router.post("/invites")
def make_invite(body: InviteRequest, db: Db, owner: Owner) -> Invite:
    """A one-time link for the owner to send, making the account if it's new."""
    exists = user_exists(db, body.user_id)
    if exists and not body.new_phone:
        raise HTTPException(
            status_code=409, detail=f"{body.user_id} already has an account."
        )
    if not exists:
        create_user(db, body.user_id)
    token = create_invite(db, body.user_id, datetime.now(UTC))
    why = "a new phone" if exists else "a new account"
    logger.info("%s invited %s for %s", owner, body.user_id, why)
    return Invite(user_id=body.user_id, link=invite_link(token))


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
    forget_session_cookie(response)
