import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# "07:00-10:30". A closing time may be 24:00; one earlier than the opening time runs past midnight.
_WINDOW = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]-(([01][0-9]|2[0-3]):[0-5][0-9]|24:00)$")


def clean_hours(value: dict[str, str]) -> dict[str, str]:
    """Check every day and write its windows one way. An empty day means closed."""
    cleaned: dict[str, str] = {}

    for day, text in value.items():
        if day not in DAYS:
            raise ValueError(f"unknown day {day!r}")

        windows = [part.replace(" ", "") for part in (text or "").split(",") if part.strip()]

        if len(windows) > 4:
            raise ValueError(f"{day}: at most 4 opening times a day")

        for window in windows:
            if not _WINDOW.match(window) or window.split("-")[0] == window.split("-")[1]:
                raise ValueError(f'{day}: write opening times like "07:00-10:30, 19:00-22:00"')

        cleaned[day] = ", ".join(windows)

    return cleaned


class FoodCourtResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str | None = None
    walk_minutes: int | None = None
    hours: dict[str, str]
    note: str | None = None


class FoodCourtAdminResponse(FoodCourtResponse):
    is_active: bool


class FoodCourtCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=60)
    location: str | None = Field(None, max_length=120)
    walk_minutes: int | None = Field(None, ge=1, le=120)
    hours: dict[str, str]
    note: str | None = Field(None, max_length=300)

    @field_validator("hours")
    @classmethod
    def _hours(cls, value):
        return clean_hours(value)


class FoodCourtUpdate(BaseModel):
    """Only the fields that are sent change; unknown fields are a 422. Send null to clear an optional field."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=2, max_length=60)
    location: str | None = Field(None, max_length=120)
    walk_minutes: int | None = Field(None, ge=1, le=120)
    hours: dict[str, str] | None = None
    note: str | None = Field(None, max_length=300)
    is_active: bool | None = None

    @field_validator("hours")
    @classmethod
    def _hours(cls, value):
        return None if value is None else clean_hours(value)
