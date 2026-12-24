"""Request and response bodies for /auth (ARCHITECTURE 8). Passwords never appear in a response or an error:
the validation handler returns only `loc`, `msg` and `type` (core/errors.py)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.modules.auth.passwords import MAX_LENGTH, MIN_LENGTH

# The DB allows 3-254 characters (users_email_chk). This is a sanity check, not full RFC 5322 parsing: the
# address is never emailed in Phase 1 (reset links go to the server log, F20).
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
NewPassword = Annotated[str, Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)]
AnyPassword = Annotated[str, Field(min_length=1, max_length=MAX_LENGTH)]


class SignupIn(BaseModel):
    email: Email
    password: NewPassword


class LoginIn(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]
    password: AnyPassword


class PasswordChangeIn(BaseModel):
    current_password: AnyPassword
    new_password: NewPassword


class TokenOut(BaseModel):
    """The access token goes in the body and is kept in memory by the client, never in localStorage (BR-A2).
    The refresh token goes only in the httpOnly cookie."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - the OAuth 2 scheme name, not a secret
    expires_in: int  # seconds
