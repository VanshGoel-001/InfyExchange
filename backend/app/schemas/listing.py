from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.enums import (
    ItemCondition,
    ListingStatus,
    ListingType,
)
from app.utils.ids import BodyId
from app.utils.money import whole_rupees


class ListingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    title: str
    brand: str | None = None
    # The subcategory's slug (see GET /categories).
    category: str
    listing_type: ListingType
    price: int
    price_unit: str | None
    condition: ItemCondition
    location: str
    pickup_area_id: int | None = None
    pickup_area: str | None = None
    block_no: int | None = None
    description: str
    status: ListingStatus
    created_at: datetime
    expires_at: datetime

    owner_name: str | None = None
    owner_role: str | None = None
    owner_avatar_url: str | None = None
    image_url: str | None = None


class ListingImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    image_url: str


class ListingDetailResponse(ListingResponse):
    images: list[ListingImageResponse]
    owner_name: str
    # For the owner card: whether their email is confirmed, and when their account was made.
    owner_verified: bool = False
    owner_joined: datetime | None = None


class ListingUpdate(BaseModel):
    """The only thing an owner can change after posting is the price.

    Everything else is locked so people who already enquired are not misled;
    unknown fields are a 422 rather than silently ignored.
    """

    model_config = ConfigDict(extra="forbid")

    # Whole rupees; the upper bound mirrors the SPA (src/utils/validate.js) and the 32-bit column.
    price: int = Field(ge=1, le=10_000_000)

    _whole = field_validator("price", mode="before")(whole_rupees)


class HeroPin(BaseModel):
    """Pin a listing to the Home hero. With two already pinned, name the one it replaces."""

    replace_listing_id: BodyId | None = None
