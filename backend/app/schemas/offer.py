from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.ids import BodyId
from app.utils.text import visible_length


class OfferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    listing_id: BodyId
    message: str | None = Field(default=None, max_length=300)

    @field_validator("message", mode="before")
    @classmethod
    def clean(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class OfferResponse(BaseModel):
    """An offer as the person on either side sees it. No contact details: those only ever come through an accepted enquiry."""

    id: int
    need_id: int
    need_title: str
    listing_id: int
    listing_title: str
    listing_price: int
    listing_price_unit: str | None = None
    listing_image_url: str | None = None
    offerer_name: str
    offerer_avatar_url: str | None = None
    need_owner_name: str
    message: str | None
    status: str
    interest_id: int | None
    created_at: datetime


class ListingReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=500)

    @field_validator("reason")
    @classmethod
    def has_substance(cls, value: str) -> str:
        value = " ".join(value.split())
        if visible_length(value) < 5:
            raise ValueError("Please say a little more about what is wrong")
        return value


class ListingReportDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(pattern="^(resolve|dismiss)$")
    note: str | None = Field(default=None, max_length=300)

    @field_validator("note", mode="before")
    @classmethod
    def clean(cls, value):
        return value.strip() or None if isinstance(value, str) else value
