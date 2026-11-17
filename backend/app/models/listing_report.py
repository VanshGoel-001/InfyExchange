from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ListingReport(Base):
    """A member's report that a listing breaks the rules. An admin resolves it or dismisses it.

    Kept apart from `reports`, which are reports about a person in a chat. The report keeps the listing's
    title because the listing may be removed as a result.
    """

    __tablename__ = "listing_reports"

    id: Mapped[int] = mapped_column(primary_key=True)

    listing_id: Mapped[int | None] = mapped_column(
        ForeignKey("listings.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    listing_title: Mapped[str] = mapped_column(String(150), nullable=False)

    reporter_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    reason: Mapped[str] = mapped_column(String(500), nullable=False)

    # OPEN, RESOLVED or DISMISSED.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN", server_default=text("'OPEN'"), index=True)

    # What the admin did or why they dismissed it.
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    resolved_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    reporter = relationship("User", foreign_keys=[reporter_id])
    resolved_by = relationship("User", foreign_keys=[resolved_by_id])
