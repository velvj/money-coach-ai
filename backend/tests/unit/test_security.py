"""Passwords, the common-password list, opaque tokens and key files (PRD BR-A1; ADR-0008)."""

import stat
import sys
from pathlib import Path

import pytest

from app.core.errors import ProblemError, ProblemType
from app.core.security import (
    generate_keys,
    hash_password,
    hash_token,
    key_id,
    load_signing_key,
    load_verify_keys,
    new_opaque_token,
    verify_password,
)
from app.modules.auth.passwords import TOO_COMMON, check_new_password, common_passwords, is_common


async def test_argon2_hash_and_verify() -> None:
    hashed = await hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")  # pwdlib's recommended hasher (ARCH 3.2)
    assert await verify_password("correct horse battery", hashed)
    assert not await verify_password("wrong horse battery", hashed)


async def test_unknown_user_still_does_the_work_and_fails() -> None:
    assert await verify_password("anything at all", None) is False


def test_opaque_tokens() -> None:
    a, b = new_opaque_token(), new_opaque_token()
    assert a != b and len(a) >= 43  # 32 random bytes, URL-safe
    assert len(hash_token(a)) == 32  # matches the DB CHECK octet_length(token_hash) = 32


def test_common_list_is_django_s_file_unchanged() -> None:
    words = common_passwords()
    assert len(words) == 19_640  # data/README.md
    assert all(w == w.lower() for w in words)


@pytest.mark.parametrize("password", ["1234567890", "QWERTYUIOP", "1q2w3e4r5t"])
def test_common_passwords_are_found_ignoring_case(password: str) -> None:
    assert is_common(password)
    with pytest.raises(ProblemError) as caught:
        check_new_password(password)
    assert caught.value.status == 422
    assert caught.value.type_ is ProblemType.PASSWORD_TOO_COMMON
    assert caught.value.detail == TOO_COMMON == "This password is too common. Choose another one."


def test_uncommon_password_passes() -> None:
    check_new_password("plum-kettle-orbit-41")


def test_keys_are_made_once_and_never_overwritten(tmp_path: Path) -> None:
    created = generate_keys(tmp_path)
    assert sorted(p.name for p in created) == [
        "access.key",
        "access.pub",
        "mcp-context.key",
        "mcp-context.pub",
    ]
    before = (tmp_path / "access.key").read_bytes()
    assert generate_keys(tmp_path) == []
    assert (tmp_path / "access.key").read_bytes() == before
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / "access.key").stat().st_mode) == 0o600


def test_access_and_mcp_keys_differ(tmp_path: Path) -> None:
    generate_keys(tmp_path)
    access, mcp = load_signing_key("access", tmp_path), load_signing_key("mcp-context", tmp_path)
    assert access.kid != mcp.kid
    assert set(load_verify_keys("access", tmp_path)) == {access.kid}
    assert key_id(access.key.public_key()) == access.kid and len(access.kid) == 16


def test_missing_keys_explain_the_fix(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="uv run task keys"):
        load_signing_key("access", tmp_path / "nothing-here")
