from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NeedOffer(Base):
    """Someone offering one of their own listings to the person who posted a need.

    Accepting it opens the normal enquiry (the need's owner becomes the interested person), so chat,
    contact reveal, closing a deal and notifications all work as they already do.
    """

    __tablename__ = "need_offers"
    __table_args__ = (UniqueConstraint("need_id", "listing_id", name="uq_need_offer_need_listing"),)

    id: Mapped[int] = mapped_column(primary_key=True)

    need_id: Mapped[int] = mapped_column(
        ForeignKey("needs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    listing_id: Mapped[int] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    offerer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    message: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # PENDING, ACCEPTED or DECLINED.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="PENDING", server_default=text("'PENDING'"), index=True)

    # The enquiry opened when the offer was accepted.
    interest_id: Mapped[int | None] = mapped_column(
        ForeignKey("interests.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    need = relationship("Need", back_populates="offers")
    listing = relationship("Listing", back_populates="offers")
    offerer = relationship("User", foreign_keys=[offerer_id])
