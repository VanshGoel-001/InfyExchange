from datetime import date
import re

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.user import _not_in_future
from app.utils.enums import UserRole
from app.utils.names import is_valid_name
from app.utils.phone import validate_indian_mobile


def check_password_strength(value: str) -> str:
    """Require at least one letter and one digit alongside the length rule."""
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError(
            "Password must contain at least one letter and one number"
        )
    return value


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)

    @field_validator("name")
    @classmethod
    def name_is_plain(cls, value: str) -> str:
        if not is_valid_name(value):
            raise ValueError("Use only letters, spaces and . ' - in your name")
        return value

    email: EmailStr

    # No longer asked at sign-up (it is collected with the first post or enquiry); still accepted from older clients.
    phone: str | None = Field(default=None, max_length=25)

    password: str = Field(
        min_length=8,
        max_length=100,
    )

    role: UserRole

    joining_date: date

    # Same rule as completing or editing the profile (and the form): no joining date in the future.
    _check_date = field_validator("joining_date")(_not_in_future)

    @field_validator("phone")
    @classmethod
    def phone_is_indian_mobile(cls, value: str | None) -> str | None:
        return validate_indian_mobile(value) if value else None

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        return check_password_strength(value)


class LoginRequest(BaseModel):
    email: EmailStr

    password: str = Field(max_length=100)


class GoogleLoginRequest(BaseModel):
    # The ID token (a JWT) returned by Google Sign-In.
    credential: str = Field(min_length=1, max_length=4096)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class EmailCodeRequest(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^[0-9]{6}$")
    new_password: str = Field(min_length=8, max_length=100)

    _strength = field_validator("new_password")(check_password_strength)


class DeleteAccount(BaseModel):
    """Proof it is really the member: their password, or (for an account with none) the emailed code."""

    password: str | None = Field(default=None, max_length=100)
    code: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


class PasswordChange(BaseModel):
    """Set a first password (Google accounts) or change one (the current password is then required)."""

    current_password: str | None = Field(default=None, max_length=100)
    new_password: str = Field(min_length=8, max_length=100)

    _strength = field_validator("new_password")(check_password_strength)
