from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PhoneHistory(Base):
    """Every change of a member's phone number, so a disputed number can be traced by an admin."""

    __tablename__ = "phone_history"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Empty for the first number a member saves.
    old_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)

    new_phone: Mapped[str] = mapped_column(String(20), nullable=False)

    changed_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
