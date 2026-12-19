from datetime import UTC, datetime

import pytest

from app.passkeys import (
    CHALLENGE_LENGTH,
    RP_ID,
    PasskeyError,
    register,
    registration_options,
    sign_in,
    sign_in_options,
)
from tests.fake_phone import FakePhone, b64

NOW = datetime(2026, 12, 19, 21, 0, tzinfo=UTC)


def add_passkey(conn, phone: FakePhone, user_id: str = "me") -> None:
    challenge_id, options = registration_options(conn, user_id, NOW)
    register(conn, user_id, challenge_id, phone.create(options), NOW)


def test_a_new_passkey_signs_in(conn):
    phone = FakePhone()
    add_passkey(conn, phone)

    challenge_id, options = sign_in_options(conn, NOW)

    assert sign_in(conn, challenge_id, phone.sign(options), NOW) == "me"


def test_each_passkey_signs_in_as_its_own_user(conn):
    mine, theirs = FakePhone(), FakePhone()
    add_passkey(conn, mine, "me")
    add_passkey(conn, theirs, "anna")

    challenge_id, options = sign_in_options(conn, NOW)

    assert sign_in(conn, challenge_id, theirs.sign(options), NOW) == "anna"


def test_passkeys_need_face_id_and_are_kept_on_the_phone(conn):
    _, options = registration_options(conn, "me", NOW)

    assert options["rp"]["id"] == RP_ID
    assert options["authenticatorSelection"]["residentKey"] == "required"
    assert options["authenticatorSelection"]["userVerification"] == "required"


def test_a_phone_with_a_passkey_isnt_asked_to_make_another(conn):
    phone = FakePhone()
    add_passkey(conn, phone)

    _, options = registration_options(conn, "me", NOW)

    assert [c["id"] for c in options["excludeCredentials"]] == [b64(phone.passkey_id)]


def test_passkey_made_for_another_site_is_refused(conn):
    phone = FakePhone(origin="https://bus-alarm.example.com")
    challenge_id, options = registration_options(conn, "me", NOW)

    with pytest.raises(PasskeyError):
        register(conn, "me", challenge_id, phone.create(options), NOW)

    assert conn.execute("SELECT COUNT(*) FROM passkeys").fetchone() == (0,)


def test_a_passkey_made_without_face_id_is_refused(conn):
    challenge_id, options = registration_options(conn, "me", NOW)

    with pytest.raises(PasskeyError):
        register(
            conn, "me", challenge_id, FakePhone(face_id=False).create(options), NOW
        )


def test_signing_in_without_face_id_is_refused(conn):
    phone = FakePhone()
    add_passkey(conn, phone)
    phone.face_id = False
    challenge_id, options = sign_in_options(conn, NOW)

    with pytest.raises(PasskeyError):
        sign_in(conn, challenge_id, phone.sign(options), NOW)


def test_unknown_passkey_cant_sign_in(conn):
    challenge_id, options = sign_in_options(conn, NOW)

    with pytest.raises(PasskeyError, match="unknown passkey"):
        sign_in(conn, challenge_id, FakePhone().sign(options), NOW)


def test_a_copied_passkey_id_without_the_key_cant_sign_in(conn):
    phone = FakePhone()
    add_passkey(conn, phone)
    impostor = FakePhone()
    impostor.passkey_id = phone.passkey_id

    challenge_id, options = sign_in_options(conn, NOW)

    with pytest.raises(PasskeyError):
        sign_in(conn, challenge_id, impostor.sign(options), NOW)


def test_a_challenge_works_once(conn):
    phone = FakePhone()
    add_passkey(conn, phone)
    challenge_id, options = sign_in_options(conn, NOW)
    answer = phone.sign(options)
    sign_in(conn, challenge_id, answer, NOW)

    with pytest.raises(PasskeyError, match="challenge"):
        sign_in(conn, challenge_id, answer, NOW)


def test_a_challenge_runs_out(conn):
    phone = FakePhone()
    add_passkey(conn, phone)
    challenge_id, options = sign_in_options(conn, NOW)

    with pytest.raises(PasskeyError, match="challenge"):
        sign_in(conn, challenge_id, phone.sign(options), NOW + CHALLENGE_LENGTH)


def test_an_answer_to_a_different_challenge_is_refused(conn):
    phone = FakePhone()
    add_passkey(conn, phone)
    _, first = sign_in_options(conn, NOW)
    second_id, _ = sign_in_options(conn, NOW)

    with pytest.raises(PasskeyError):
        sign_in(conn, second_id, phone.sign(first), NOW)


def test_a_broken_answer_is_refused(conn):
    challenge_id, _ = sign_in_options(conn, NOW)

    with pytest.raises(PasskeyError):
        sign_in(conn, challenge_id, {"id": "not a passkey"}, NOW)
