"""The specification for the OWNER'S hand-written access-token code (app/core/tokens.py; ADR-0008; RFC 8725).

Run only these while you write it:   uv run pytest tests/unit/test_tokens.py -v
"""

import base64
import hashlib
import hmac
import json
import shutil
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.security import generate_keys, key_id, load_signing_key
from app.core.tokens import (
    ACCESS_AUDIENCE,
    ACCESS_TOKEN_TTL,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
)

USER = uuid.UUID("0190a000-0000-7000-8000-0000000000aa")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _claims(**overrides: object) -> dict[str, object]:
    now = datetime.now(UTC)
    claims: dict[str, object] = {
        "sub": str(USER),
        "role": "user",
        "typ": "access",
        "aud": ACCESS_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=15),
    }
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


def _sign(claims: dict[str, object], key: Ed25519PrivateKey | None = None, kid: str | None = None) -> str:
    """A token signed like the real one, so each test changes exactly one thing."""
    signing = load_signing_key("access")
    return jwt.encode(claims, key or signing.key, algorithm="EdDSA", headers={"kid": kid or signing.kid})


# --- creating ----------------------------------------------------------------------------------------


def test_round_trip() -> None:
    claims = decode_access_token(create_access_token(USER, "admin"))
    assert (claims.user_id, claims.role) == (USER, "admin")


def test_header_is_eddsa_with_the_access_kid() -> None:
    header = jwt.get_unverified_header(create_access_token(USER, "user"))
    assert header["alg"] == "EdDSA"
    assert header["kid"] == load_signing_key("access").kid


def test_claims_are_exactly_the_contract() -> None:
    now = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
    token = create_access_token(USER, "user", now=now)
    payload = jwt.decode(token, options={"verify_signature": False})
    assert payload == {
        "sub": str(USER),
        "role": "user",
        "typ": "access",
        "aud": "moneycoach-api",
        "iat": int(now.timestamp()),
        "exp": int((now + ACCESS_TOKEN_TTL).timestamp()),
    }
    assert ACCESS_TOKEN_TTL == timedelta(minutes=15)  # BR-A2


def test_expires_at_is_returned() -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    claims = decode_access_token(create_access_token(USER, "user", now=now))
    assert claims.expires_at == now + ACCESS_TOKEN_TTL


# --- refusing (every one must raise InvalidTokenError, never anything else) ---------------------------


def test_expired_token() -> None:
    old = datetime.now(UTC) - timedelta(minutes=16)
    with pytest.raises(InvalidTokenError):
        decode_access_token(create_access_token(USER, "user", now=old))


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "mcp"},  # another audience (RFC 8725 3.9)
        {"typ": "mcp-context"},  # another token type (ADR-0008)
        {"typ": None},  # type missing
        {"sub": None},  # subject missing
        {"exp": None},  # expiry missing
        {"iat": None},  # issued-at missing
        {"aud": None},  # audience missing
        {"role": "superuser"},  # not a role
        {"sub": "not-a-uuid"},
    ],
)
def test_wrong_or_missing_claims(overrides: dict[str, object]) -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token(_sign(_claims(**overrides)))


def test_alg_none_is_refused() -> None:
    header = _b64(json.dumps({"alg": "none", "typ": "JWT", "kid": load_signing_key("access").kid}).encode())
    payload = _b64(json.dumps(_claims(iat=1, exp=4102444800)).encode())
    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{payload}.")


def test_hs256_signed_with_the_public_key_is_refused() -> None:
    """The classic algorithm-confusion attack: the public key used as an HMAC secret (RFC 8725 2.1)."""
    signing = load_signing_key("access")
    public_pem = signing.key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": signing.kid}).encode())
    payload = _b64(json.dumps(_claims(iat=1, exp=4102444800)).encode())
    signature = _b64(hmac.new(public_pem, f"{header}.{payload}".encode(), hashlib.sha256).digest())
    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{payload}.{signature}")


def test_signed_by_an_unknown_key() -> None:
    stranger = Ed25519PrivateKey.generate()
    with pytest.raises(InvalidTokenError):
        decode_access_token(_sign(_claims(), key=stranger, kid=key_id(stranger.public_key())))


def test_known_kid_but_wrong_key() -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token(_sign(_claims(), key=Ed25519PrivateKey.generate()))


def test_mcp_context_key_cannot_sign_access_tokens() -> None:
    mcp = load_signing_key("mcp-context")
    with pytest.raises(InvalidTokenError):
        decode_access_token(_sign(_claims(), key=mcp.key, kid=mcp.kid))


def test_tampered_payload() -> None:
    header, _, signature = create_access_token(USER, "user").split(".")
    forged = _b64(json.dumps(_claims(role="admin", iat=1, exp=4102444800)).encode())
    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{forged}.{signature}")


@pytest.mark.parametrize("junk", ["", "abc", "a.b.c", "Bearer x", "...."])
def test_junk(junk: str) -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token(junk)


def test_error_message_never_contains_the_token() -> None:
    token = _sign(_claims(aud="mcp"))
    with pytest.raises(InvalidTokenError) as caught:
        decode_access_token(token)
    assert token not in str(caught.value)


# --- key rotation (ADR-0008: the old public key is kept until its tokens expire) -----------------------


def test_old_key_still_verifies_after_rotation(tmp_path: Path) -> None:
    before, after = tmp_path / "before", tmp_path / "after"
    generate_keys(before)
    old_token = create_access_token(USER, "user", keys_dir=before)
    old_kid = load_signing_key("access", before).kid
    after.mkdir()
    shutil.copy(before / "access.pub", after / f"access.{old_kid}.pub")  # keep the old public key
    generate_keys(after)  # a new pair becomes the signing key
    new_token = create_access_token(USER, "user", keys_dir=after)
    assert load_signing_key("access", after).kid != old_kid
    assert decode_access_token(old_token, keys_dir=after).user_id == USER
    assert decode_access_token(new_token, keys_dir=after).user_id == USER
