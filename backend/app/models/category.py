from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Category(Base):
    """A main category (no parent) or a subcategory under one. Listings and needs belong to a subcategory.

    Edited by admins. A category in use is hidden or merged, never deleted, and its slug never changes:
    slugs are in links and in the record of removed items.
    """

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)

    slug: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)

    label: Mapped[str] = mapped_column(String(60), nullable=False)

    # A key from the fixed set of line icons the site knows (src/utils/categoryIcons.js), never free text.
    icon: Mapped[str] = mapped_column(String(30), nullable=False, default="package")

    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id"),
        nullable=True,
        index=True,
    )

    # BOTH, LISTING or NEED: which posting form offers it ("Late-night snacks" is for needs only).
    applies_to: Mapped[str] = mapped_column(String(10), nullable=False, default="BOTH", server_default=text("'BOTH'"))

    # Comma-separated words that find this category in search and in the posting form's suggestions.
    keywords: Mapped[str | None] = mapped_column(Text, nullable=True)

    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
