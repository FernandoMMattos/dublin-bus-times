"""A pretend phone for the tests: makes and uses passkeys the way Face ID does.

It signs with a real key, so the server checks real signatures. This is a
simplified passkey (no attestation, the counter stays at 0 like iCloud
Keychain), but it's enough for the webauthn library to accept.
"""

import base64
import hashlib
import json
import secrets
from typing import Any

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from app.passkeys import APP_ORIGIN, RP_ID

USER_PRESENT = 0x01
USER_VERIFIED = 0x04  # Face ID, Touch ID or passcode
HAS_NEW_KEY = 0x40


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class FakePhone:
    def __init__(self, origin: str = APP_ORIGIN, face_id: bool = True) -> None:
        self.origin = origin
        self.face_id = face_id
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.passkey_id = secrets.token_bytes(16)
        self.user_handle = ""

    def create(self, options: dict[str, Any]) -> dict[str, Any]:
        """What the phone sends after "Create passkey" and Face ID."""
        self.user_handle = options["user"]["id"]
        public = self.key.public_key().public_numbers()
        # The public key in COSE format: EC2 key type, ES256, P-256 curve, x, y.
        cose_key = cbor2.dumps(
            {
                1: 2,
                3: -7,
                -1: 1,
                -2: public.x.to_bytes(32, "big"),
                -3: public.y.to_bytes(32, "big"),
            }
        )
        new_key = (
            bytes(16)  # which kind of authenticator: unknown
            + len(self.passkey_id).to_bytes(2, "big")
            + self.passkey_id
            + cose_key
        )
        attestation = cbor2.dumps(
            {
                "fmt": "none",
                "attStmt": {},
                "authData": self._auth_data(HAS_NEW_KEY) + new_key,
            }
        )
        client_data = self._client_data("webauthn.create", options)
        return {
            "id": b64(self.passkey_id),
            "rawId": b64(self.passkey_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(client_data),
                "attestationObject": b64(attestation),
            },
        }

    def sign(self, options: dict[str, Any]) -> dict[str, Any]:
        """What the phone sends after "Sign in" and Face ID."""
        auth_data = self._auth_data()
        client_data = self._client_data("webauthn.get", options)
        signature = self.key.sign(
            auth_data + hashlib.sha256(client_data).digest(),
            ec.ECDSA(hashes.SHA256()),
        )
        return {
            "id": b64(self.passkey_id),
            "rawId": b64(self.passkey_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(client_data),
                "authenticatorData": b64(auth_data),
                "signature": b64(signature),
                "userHandle": self.user_handle,
            },
        }

    def _client_data(self, kind: str, options: dict[str, Any]) -> bytes:
        # The browser writes this, not the page: the origin can't be faked by
        # a look-alike site.
        return json.dumps(
            {"type": kind, "challenge": options["challenge"], "origin": self.origin}
        ).encode()

    def _auth_data(self, flags: int = 0) -> bytes:
        flags |= USER_PRESENT
        if self.face_id:
            flags |= USER_VERIFIED
        rp_id_hash = hashlib.sha256(RP_ID.encode()).digest()
        sign_count = (0).to_bytes(4, "big")
        return rp_id_hash + bytes([flags]) + sign_count
