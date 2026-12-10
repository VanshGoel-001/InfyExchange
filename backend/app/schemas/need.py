from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.enums import (
    NeedStatus,
    NeedType,
)
from app.utils.money import whole_rupees
from app.utils.text import clean_text


class NeedCreate(BaseModel):
    title: str = Field(
        min_length=2,
        max_length=150,
    )

    # A subcategory slug from GET /categories (the old fixed codes are still accepted).
    category: str = Field(min_length=1, max_length=40)

    need_type: NeedType

    duration: str | None = Field(
        default=None,
        max_length=100,
    )

    budget: int = Field(
        default=0,
        ge=0,
        # Mirrors the SPA and keeps the value inside PostgreSQL's 32-bit integer.
        le=10_000_000,
    )
    _whole = field_validator("budget", mode="before")(whole_rupees)

    location: str = Field(
        min_length=2,
        max_length=100,
    )

    description: str = Field(
        min_length=2,
        max_length=2000,
    )

    # Only read when the member has no number yet: their first post saves it.
    phone: str | None = Field(
        default=None,
        max_length=25,
    )

    # Runs before the length rules, so "   " is rejected instead of saved as an empty string.
    @field_validator("title", "duration", "location", "description", mode="before")
    @classmethod
    def strip_text(cls, value):
        return clean_text(value) if isinstance(value, str) else value


class NeedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    category: str
    need_type: NeedType
    duration: str | None
    budget: int
    location: str
    description: str
    status: NeedStatus
    created_at: datetime
    expires_at: datetime

    user_name: str | None = None
    user_avatar_url: str | None = None