"""Passkeys: sign in with Face ID instead of a password.

The phone keeps a private key and the server keeps the matching public key.
To sign in, the server sends a random challenge, the phone signs it after
Face ID, and the server checks the signature with the public key. The
webauthn library does the checking.
"""

import os
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    base64url_to_bytes,
    bytes_to_base64url,
    options_to_json_dict,
    parse_authentication_credential_json,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.auth import stamp

# Where the web app is opened. A passkey only works on the site it was made
# for, so the phone won't use it on a look-alike site.
APP_ORIGIN = os.environ.get("APP_ORIGIN", "http://localhost:5173")
RP_ID = urlsplit(APP_ORIGIN).hostname or "localhost"
RP_NAME = "Bus alarm"

# How long someone has between "Sign in" and finishing Face ID.
CHALLENGE_LENGTH = timedelta(minutes=5)

SCHEMA = [
    """
CREATE TABLE IF NOT EXISTS passkeys (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    public_key BLOB NOT NULL,
    sign_count INTEGER NOT NULL
)""",
    """
CREATE TABLE IF NOT EXISTS challenges (
    id TEXT PRIMARY KEY,
    challenge BLOB NOT NULL,
    expires_at TEXT NOT NULL
)""",
]

Options = dict[str, Any]


class PasskeyError(Exception):
    """The passkey's answer didn't check out."""


def _new_challenge(conn: sqlite3.Connection, challenge: bytes, now: datetime) -> str:
    challenge_id = secrets.token_urlsafe(16)
    with conn:
        conn.execute("DELETE FROM challenges WHERE expires_at <= ?", (stamp(now),))
        conn.execute(
            "INSERT INTO challenges (id, challenge, expires_at) VALUES (?, ?, ?)",
            (challenge_id, challenge, stamp(now + CHALLENGE_LENGTH)),
        )
    return challenge_id


def _take_challenge(
    conn: sqlite3.Connection, challenge_id: str, now: datetime
) -> bytes:
    """Each challenge works once, so a copied answer can't be sent again."""
    with conn:
        row = conn.execute(
            "DELETE FROM challenges WHERE id = ? AND expires_at > ? RETURNING challenge",
            (challenge_id, stamp(now)),
        ).fetchone()
    if row is None:
        raise PasskeyError("unknown or expired challenge")
    return row[0]


def registration_options(
    conn: sqlite3.Connection, user_id: str, now: datetime
) -> tuple[str, Options]:
    """What the phone needs to make a new passkey for this user."""
    existing = conn.execute(
        "SELECT id FROM passkeys WHERE user_id = ?", (user_id,)
    ).fetchall()
    options = generate_registration_options(
        rp_id=RP_ID,
        rp_name=RP_NAME,
        user_id=user_id.encode(),
        user_name=user_id,
        # Don't make a second passkey on a phone that already has one.
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(passkey_id))
            for (passkey_id,) in existing
        ],
        authenticator_selection=AuthenticatorSelectionCriteria(
            # Saved on the phone (and in iCloud Keychain), so signing in
            # doesn't need a username: the passkey says who you are.
            resident_key=ResidentKeyRequirement.REQUIRED,
            # Face ID, Touch ID or the phone's passcode, every time.
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )
    challenge_id = _new_challenge(conn, options.challenge, now)
    return challenge_id, options_to_json_dict(options)


def register(
    conn: sqlite3.Connection,
    user_id: str,
    challenge_id: str,
    credential: dict[str, Any],
    now: datetime,
) -> None:
    """Check the phone's new passkey and save its public key."""
    challenge = _take_challenge(conn, challenge_id, now)
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=RP_ID,
            expected_origin=APP_ORIGIN,
            require_user_verification=True,
        )
    except WebAuthnException as error:
        raise PasskeyError(str(error)) from error
    with conn:
        conn.execute(
            "INSERT INTO passkeys (id, user_id, public_key, sign_count) "
            "VALUES (?, ?, ?, ?)",
            (
                bytes_to_base64url(verified.credential_id),
                user_id,
                verified.credential_public_key,
                verified.sign_count,
            ),
        )


def sign_in_options(conn: sqlite3.Connection, now: datetime) -> tuple[str, Options]:
    """What the phone needs to sign in with any passkey it has for this site."""
    options = generate_authentication_options(
        rp_id=RP_ID, user_verification=UserVerificationRequirement.REQUIRED
    )
    challenge_id = _new_challenge(conn, options.challenge, now)
    return challenge_id, options_to_json_dict(options)


def sign_in(
    conn: sqlite3.Connection,
    challenge_id: str,
    credential: dict[str, Any],
    now: datetime,
) -> str:
    """Check the phone's signed challenge and return whose passkey signed it."""
    challenge = _take_challenge(conn, challenge_id, now)
    try:
        parsed = parse_authentication_credential_json(credential)
    except WebAuthnException as error:
        raise PasskeyError(str(error)) from error

    passkey_id = bytes_to_base64url(parsed.raw_id)
    row = conn.execute(
        "SELECT user_id, public_key, sign_count FROM passkeys WHERE id = ?",
        (passkey_id,),
    ).fetchone()
    if row is None:
        raise PasskeyError("unknown passkey")
    user_id, public_key, sign_count = row

    try:
        verified = verify_authentication_response(
            credential=parsed,
            expected_challenge=challenge,
            expected_rp_id=RP_ID,
            expected_origin=APP_ORIGIN,
            credential_public_key=public_key,
            credential_current_sign_count=sign_count,
            require_user_verification=True,
        )
    except WebAuthnException as error:
        raise PasskeyError(str(error)) from error
    with conn:
        conn.execute(
            "UPDATE passkeys SET sign_count = ? WHERE id = ?",
            (verified.new_sign_count, passkey_id),
        )
    return user_id
