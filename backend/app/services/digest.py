"""Daily "new listings" email.

Sent only when DIGEST_ENABLED is on, to members who kept the option on, confirmed their address and
were seen in the last DIGEST_ACTIVE_DAYS. At most one a day each, and nothing when there is nothing new.
Run it once a day from a scheduled job: `python -m app.run_digest`.
"""

import asyncio
import hashlib
import hmac
import logging
from datetime import datetime, timedelta

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models.listing import Listing
from app.models.user import User
from app.services import email_service
from app.utils.enums import ListingStatus
from app.utils.money import format_rupees

logger = logging.getLogger(__name__)

# Distinct from the migration and maintenance locks.
_ADVISORY_LOCK_ID = 74193820418

LOOKBACK_HOURS = 24
# A little under a day, so a job that starts a few minutes early still sends.
MIN_HOURS_BETWEEN = 20
MAX_ITEMS = 10


def _signature(user_id: int) -> str:
    return hmac.new(
        settings.secret_key.encode(),
        f"digest-unsubscribe:{user_id}".encode(),
        hashlib.sha256,
    ).hexdigest()[:32]


def unsubscribe_token(user_id: int) -> str:
    """Names the member and proves the link came from us. It can only switch the digest off."""
    return f"{user_id}.{_signature(user_id)}"


def user_id_from_token(token: str) -> int | None:
    user_id, _, signature = token.partition(".")

    if not user_id.isdigit() or not hmac.compare_digest(signature, _signature(int(user_id))):
        return None

    return int(user_id)


def _price(listing: Listing) -> str:
    if listing.price <= 0:
        return "Free"
    return format_rupees(listing.price) + (f" / {listing.price_unit}" if listing.price_unit else "")


def _recipients(db: Session, now: datetime) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(
                User.is_active.is_(True),
                User.digest_opt_in.is_(True),
                User.email_verified_at.is_not(None),
                User.last_seen_at >= now - timedelta(days=settings.digest_active_days),
                or_(
                    User.last_digest_at.is_(None),
                    User.last_digest_at <= now - timedelta(hours=MIN_HOURS_BETWEEN),
                ),
            )
            .order_by(User.id)
            .limit(settings.digest_max_recipients)
        )
    )


def run_digest(now: datetime | None = None) -> dict:
    if not settings.digest_enabled:
        logger.info("Digest is switched off (DIGEST_ENABLED).")
        return {"skipped": True, "sent": 0, "failed": 0}

    now = now or datetime.utcnow()
    sent = failed = 0

    db = SessionLocal()

    try:
        # Only one run at a time, or members would get two copies. The lock ends with the transaction.
        if db.get_bind().dialect.name == "postgresql":
            if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:id)"), {"id": _ADVISORY_LOCK_ID}):
                return {"skipped": True, "sent": 0, "failed": 0}

        fresh = list(
            db.scalars(
                select(Listing)
                .where(
                    Listing.status == ListingStatus.ACTIVE,
                    Listing.created_at > now - timedelta(hours=LOOKBACK_HOURS),
                )
                .order_by(Listing.created_at.desc())
            )
        )

        if not fresh:
            return {"skipped": False, "sent": 0, "failed": 0}

        # Plain values, read once: each member's row is committed on its own below.
        news = [
            (
                listing.owner_id,
                {
                    "title": listing.title,
                    "price": _price(listing),
                    "location": listing.location,
                    "link": email_service.app_link(f"/listings/{listing.id}"),
                },
            )
            for listing in fresh
        ]

        for user_id, name, email in [(u.id, u.name, u.email) for u in _recipients(db, now)]:
            # Their own listings are not news to them.
            items = [item for owner_id, item in news if owner_id != user_id]

            if not items:
                continue

            # Saved before sending: a crash can skip one day's email, never send it twice.
            db.get(User, user_id).last_digest_at = now
            db.commit()

            try:
                asyncio.run(
                    email_service.send_digest(
                        name=name,
                        email=email,
                        items=items[:MAX_ITEMS],
                        more=max(0, len(items) - MAX_ITEMS),
                        unsubscribe_link=email_service.app_link(
                            f"/unsubscribe?token={unsubscribe_token(user_id)}"
                        ),
                    )
                )
                sent += 1
            except Exception:
                # Already logged and stored for an admin by the email service; carry on with the rest.
                failed += 1
    finally:
        db.close()

    logger.info("Digest sent %d email(s), %d failed.", sent, failed)

    return {"skipped": False, "sent": sent, "failed": failed}
