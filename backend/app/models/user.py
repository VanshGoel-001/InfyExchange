from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Enum, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.database import Base
from app.utils.enums import UserRole


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(100), nullable=False)

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )

    # Empty until the member's first post or enquiry, where it is asked for inline. Not verified.
    phone: Mapped[str | None] = mapped_column(
        String(20),
        unique=True,
        index=True,
        nullable=True,
    )

    # NULL for Google-only accounts (they have no password to verify).
    password_hash: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    # Google's stable account id ("sub" claim); the email can change, this cannot.
    google_sub: Mapped[str | None] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=True,
    )

    role: Mapped[UserRole | None] = mapped_column(
        Enum(UserRole),
        nullable=True,
    )

    is_admin: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        default=True,
        nullable=False,
    )

    joining_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    # The first number is free; after that a member may change it this many times (see routers/users.py).
    phone_edit_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )

    phone_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Set when the address is confirmed with an emailed code (or by Google). Posting and enquiring need it.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Tokens issued before this moment are refused, so a password change signs out every other session.
    pwd_changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Updated at most once an hour, for "active members" counts and to choose who gets the digest.
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    digest_opt_in: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )

    last_digest_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    avatar_public_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    PHONE_EDITS_ALLOWED = 2

    @property
    def profile_complete(self) -> bool:
        # Informational only (the profile page offers to fill these in); nothing is blocked by it.
        return self.role is not None and self.joining_date is not None

    @property
    def phone_edits_left(self) -> int:
        return max(0, self.PHONE_EDITS_ALLOWED - (self.phone_edit_count or 0))

    @property
    def email_verified(self) -> bool:
        # With the requirement switched off everyone counts as confirmed, so the site asks nobody for a code.
        return self.email_verified_at is not None or not settings.require_email_verification

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None

    listings = relationship(
        "Listing",
        back_populates="owner",
        cascade="all, delete-orphan",
    )

    needs = relationship(
        "Need",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    interests = relationship(
        "Interest",
        back_populates="interested_user",
        cascade="all, delete-orphan",
    )