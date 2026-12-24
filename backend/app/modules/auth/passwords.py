"""Password rules (PRD BR-A1): at least 10 characters, and not a common password (owner's choice, 2026-12-24).

The common list is Django's 19,640-entry file, kept unchanged in `data/` (see data/README.md for source and
licence). It is loaded once, on first use, into a set: about 20,000 short strings, well under 2 MB of memory.
"""

import gzip
from functools import lru_cache
from pathlib import Path

from app.core.errors import ProblemError, ProblemType

MIN_LENGTH = 10  # BR-A1
# Argon2 accepts any length; a cap stops a multi-megabyte "password" from tying up the hasher. NIST SP 800-63B
# asks verifiers to allow at least 64 characters, so 128 leaves room for long passphrases.
MAX_LENGTH = 128
TOO_COMMON = "This password is too common. Choose another one."  # BR-A1, word for word

_LIST = Path(__file__).parent / "data" / "common-passwords.txt.gz"


@lru_cache
def common_passwords() -> frozenset[str]:
    with gzip.open(_LIST, "rt", encoding="utf-8") as file:
        return frozenset(line.strip() for line in file if line.strip())


def is_common(password: str) -> bool:
    """Case is ignored (BR-A1); the list is all lowercase."""
    return password.lower() in common_passwords()


def check_new_password(password: str) -> None:
    """For sign-up and password change; length is already checked by the request model."""
    if is_common(password):
        raise ProblemError(422, ProblemType.PASSWORD_TOO_COMMON, TOO_COMMON)
