"""Access tokens: create and verify (PRD F2, BR-A2, BR-A6; ADR-0008; RFC 8725). OWNER'S HAND-WRITTEN PART.

The contract (tests/unit/test_tokens.py checks every line):
- Signed with Ed25519 (`EdDSA`) by `load_signing_key("access")`; header `kid` = that key's ID.
- Claims: `sub` (user ID as text), `role` (`user` | `admin`), `typ` = "access", `aud` = "moneycoach-api",
  `iat`, `exp` = iat + 15 minutes.
- Verify: pick the public key by the header's `kid`; the algorithm list is fixed in code (["EdDSA"]), never
  read from the token (RFC 8725 2.1); `aud`, `exp`, `iat`, `sub`, `typ` are required; `typ` must be "access",
  so an MCP-context token can never pass as an access token (ADR-0008).
- Any failure raises `InvalidTokenError`; the message never contains the token.

Check your work:  uv run pytest tests/unit/test_tokens.py -v
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import jwt

from app.core.security import load_signing_key, load_verify_keys

ACCESS_TOKEN_TTL = timedelta(minutes=15)  # BR-A2
ACCESS_AUDIENCE = "moneycoach-api"  # ADR-0008
ACCESS_TYPE = "access"
ALGORITHM = "EdDSA"

type Role = Literal["user", "admin"]


class InvalidTokenError(Exception):
    """The access token is missing, malformed, expired, for another audience or type, or badly signed."""


@dataclass(frozen=True, slots=True)
class AccessClaims:
    user_id: uuid.UUID
    role: Role
    expires_at: datetime


def create_access_token(
    user_id: uuid.UUID, role: Role, *, now: datetime | None = None, keys_dir: Path | None = None
) -> str:
    # 1. signing = load_signing_key("access", keys_dir)      → has .key (private key) and .kid
    # 2. issued_at = now, or the current time in UTC if now is None
    # 3. claims dict: sub (str of user_id), role, typ, aud, iat = issued_at,
    #    exp = issued_at + ACCESS_TOKEN_TTL
    # 4. return jwt.encode(claims, <private key>, algorithm=ALGORITHM, headers={"kid": <kid>})
    signing = load_signing_key("access", keys_dir)
    issued_at = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": role,
        "typ": ACCESS_TYPE,
        "aud": ACCESS_AUDIENCE,
        "iat": issued_at,
        "exp": issued_at + ACCESS_TOKEN_TTL,
    }
    return jwt.encode(claims, signing.key, algorithm=ALGORITHM, headers={"kid": signing.kid})


def decode_access_token(token: str, *, keys_dir: Path | None = None) -> AccessClaims:
    # Wrap it all in try/except (jwt.PyJWTError, ValueError) → raise InvalidTokenError("…") from the error.
    # 1. kid = jwt.get_unverified_header(token).get("kid")   (reading the header is safe; the claims are not)
    # 2. public_key = load_verify_keys("access", keys_dir).get(kid); none → InvalidTokenError
    # 3. claims = jwt.decode(token, public_key, algorithms=[ALGORITHM], audience=ACCESS_AUDIENCE,
    #                        options={"require": [...the five required claims...]})
    # 4. typ must be ACCESS_TYPE and role must be "user" or "admin", else InvalidTokenError
    # 5. return AccessClaims(user_id=UUID(sub), role=role, expires_at=datetime.fromtimestamp(exp, UTC))
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        public_key = load_verify_keys("access", keys_dir).get(kid) if isinstance(kid, str) else None
        if public_key is None:
            raise InvalidTokenError("unknown signing key")
        claims = jwt.decode(
            token,
            public_key,
            algorithms=[ALGORITHM],
            audience=ACCESS_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "aud", "typ"]},
        )
        if claims["typ"] != ACCESS_TYPE or claims.get("role") not in ("user", "admin"):
            raise InvalidTokenError("wrong token type or role")
        return AccessClaims(
            user_id=uuid.UUID(claims["sub"]),
            role=claims["role"],
            expires_at=datetime.fromtimestamp(claims["exp"], UTC),
        )
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidTokenError("invalid access token") from exc
