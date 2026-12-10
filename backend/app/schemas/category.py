from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.ids import BodyId

AppliesTo = Literal["BOTH", "LISTING", "NEED"]

# The line icons the site can draw (src/utils/categoryIcons.js). Anything else is refused.
ICON_KEYS = {
    "trophy", "laptop", "gem", "shirt", "cookie", "book", "package", "dumbbell", "headphones",
    "smartphone", "watch", "backpack", "music", "bike", "gamepad", "pen", "luggage", "tag",
}


def _clean(value: str | None) -> str | None:
    return " ".join(value.split()) if isinstance(value, str) else value


def _keywords(value: str | None) -> str | None:
    if value is None:
        return None
    words = [" ".join(part.split()).lower() for part in value.split(",")]
    return ", ".join(dict.fromkeys(word for word in words if word)) or None


def _icon(value: str | None) -> str | None:
    if value is not None and value not in ICON_KEYS:
        raise ValueError("Choose an icon from the list")
    return value


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=2, max_length=60)
    # Empty: a new main category. Otherwise the id of the main category it goes under.
    parent_id: int | None = None
    icon: str | None = None
    keywords: str | None = Field(default=None, max_length=500)
    applies_to: AppliesTo = "BOTH"

    _label = field_validator("label", mode="before")(_clean)
    _kw = field_validator("keywords")(_keywords)
    _ic = field_validator("icon")(_icon)


class CategoryUpdate(BaseModel):
    """Everything except the slug, which never changes."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=2, max_length=60)
    icon: str | None = None
    keywords: str | None = Field(default=None, max_length=500)
    applies_to: AppliesTo | None = None
    is_active: bool | None = None
    parent_id: int | None = None
    move: Literal["up", "down"] | None = None

    _label = field_validator("label", mode="before")(_clean)
    _kw = field_validator("keywords")(_keywords)
    _ic = field_validator("icon")(_icon)


class CategoryMerge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    into_id: BodyId


class CategoryChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(min_length=1, max_length=40)
