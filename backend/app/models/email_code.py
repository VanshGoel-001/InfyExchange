from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class EmailCode(Base):
    """A one-time 6-digit code sent by email: to confirm an address or to reset a password.

    Only a keyed hash of the code is stored. One live code per member and purpose.
    """

    __tablename__ = "email_codes"
    __table_args__ = (UniqueConstraint("user_id", "purpose", name="uq_email_code_user_purpose"),)

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # "verify_email" or "reset_password".
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)

    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Wrong guesses so far; the code is burned when the limit is reached.
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
