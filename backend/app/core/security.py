"""Passwords, signing keys and opaque tokens (PRD F2, BR-A1; ADR-0008; ARCHITECTURE 3.2 and 11).

- Passwords: Argon2 through pwdlib's recommended settings. Hashing is slow on purpose, so it runs in a worker
  thread and never blocks the event loop.
- Keys: one Ed25519 key pair per JWT type (`access`, `mcp-context`), PEM files in `keys/` made by
  `uv run task keys`. The `kid` is the first 16 hex characters of the SHA-256 of the raw public key.
  Rotation: keep the old public key as `<type>.<kid>.pub` until its tokens have expired; every `<type>*.pub`
  file is accepted for verification, and only `<type>.key` signs.
- Opaque tokens (refresh, budget confirmation, reset): 32 random bytes, URL-safe; only their SHA-256 is
  stored (32 bytes, matching the `octet_length = 32` CHECK in DB_DESIGN 4.1).

The JWT code itself (create and verify an access token) is the owner's hand-written part: `core/tokens.py`.
"""

import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from pwdlib import PasswordHash

from app.core.settings import get_settings

type KeyType = Literal["access", "mcp-context"]
KEY_TYPES: tuple[KeyType, ...] = ("access", "mcp-context")

# --- passwords -----------------------------------------------------------------------------------------

_hasher = PasswordHash.recommended()


@lru_cache
def _dummy_hash() -> str:
    # Verified against when the email is unknown, so a wrong email takes as long as a wrong password and
    # timing doesn't reveal which emails exist (BR-A5: one generic answer).
    return _hasher.hash(secrets.token_urlsafe(16))


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    """False for a wrong password, and also (after the same work) when there is no user."""
    if password_hash is None:
        await asyncio.to_thread(_hasher.verify, password, _dummy_hash())
        return False
    return await asyncio.to_thread(_hasher.verify, password, password_hash)


# --- opaque tokens -------------------------------------------------------------------------------------


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


# --- signing keys --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SigningKey:
    kid: str
    key: Ed25519PrivateKey


def key_id(public_key: Ed25519PublicKey) -> str:
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def _keys_dir(keys_dir: Path | None) -> Path:
    return keys_dir or get_settings().keys_dir


def generate_keys(keys_dir: Path) -> list[Path]:
    """Create any missing key pair, never overwriting one (that would log every user out)."""
    keys_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for kind in KEY_TYPES:
        private_path, public_path = keys_dir / f"{kind}.key", keys_dir / f"{kind}.pub"
        if private_path.exists():
            continue
        private = Ed25519PrivateKey.generate()
        private_path.write_bytes(
            private.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        private_path.chmod(0o600)
        public_path.write_bytes(
            private.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )
        created += [private_path, public_path]
    return created


@lru_cache
def load_signing_key(kind: KeyType, keys_dir: Path | None = None) -> SigningKey:
    path = _keys_dir(keys_dir) / f"{kind}.key"
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except FileNotFoundError as exc:
        raise RuntimeError(f"Missing {path}. Run `uv run task keys` from backend/ (ADR-0008).") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise RuntimeError(f"{path} is not an Ed25519 private key")
    return SigningKey(kid=key_id(key.public_key()), key=key)


@lru_cache
def load_verify_keys(kind: KeyType, keys_dir: Path | None = None) -> dict[str, Ed25519PublicKey]:
    """Every public key of this type, by kid: the current one plus any kept for rotation."""
    keys: dict[str, Ed25519PublicKey] = {}
    for path in sorted(_keys_dir(keys_dir).glob(f"{kind}*.pub")):
        key = serialization.load_pem_public_key(path.read_bytes())
        if isinstance(key, Ed25519PublicKey):
            keys[key_id(key)] = key
    if not keys:
        raise RuntimeError(f"No {kind} public key in {_keys_dir(keys_dir)}. Run `uv run task keys`.")
    return keys
