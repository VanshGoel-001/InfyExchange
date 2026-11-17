from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.utils.enums import UserRole
from app.utils.phone import validate_indian_mobile


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    # None until a Google-created account finishes the profile step.
    phone: str | None = None
    role: UserRole | None = None
    is_admin: bool = False
    is_active: bool = True
    joining_date: date | None = None
    created_at: datetime
    # True once role and joining date are filled in. Informational: nothing is blocked by it.
    profile_complete: bool = True
    phone_edits_left: int = 0
    email_verified: bool = True
    has_password: bool = True
    avatar_url: str | None = None
    digest_opt_in: bool = True


def _not_in_future(value: date | None) -> date | None:
    if value is not None and value > date.today():
        raise ValueError("Joining date cannot be in the future")
    return value


class CompleteProfileRequest(BaseModel):
    """First-time details for an account created through Google sign-in."""

    model_config = ConfigDict(extra="forbid")

    # Older clients send the phone here; newer ones collect it with the first post or enquiry.
    phone: str | None = Field(default=None, max_length=25)
    role: UserRole
    joining_date: date

    _check_date = field_validator("joining_date")(_not_in_future)

    @field_validator("phone")
    @classmethod
    def _check_phone(cls, value: str | None) -> str | None:
        return validate_indian_mobile(value) if value else None


class ProfileUpdate(BaseModel):
    """What a user may change later. Name and email are deliberately absent; the phone has its own endpoint."""

    model_config = ConfigDict(extra="forbid")

    role: UserRole | None = None
    joining_date: date | None = None
    digest_opt_in: bool | None = None

    _check_date = field_validator("joining_date")(_not_in_future)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.role is None and self.joining_date is None and self.digest_opt_in is None:
            raise ValueError("Provide a role or a joining date to update")
        return self


class PhoneUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(max_length=25)

    _check_phone = field_validator("phone")(validate_indian_mobile)


class PhoneResponse(BaseModel):
    phone: str
    edits_left: int


class UserActivitySummary(BaseModel):
    my_listings_count: int
    my_needs_count: int
    my_interests_count: int
    requests_received_count: int
    pending_requests_received_count: int
