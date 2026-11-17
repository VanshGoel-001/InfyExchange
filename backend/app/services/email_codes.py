"""One-time 6-digit codes sent by email: confirming an address and resetting a password.

A code is typed into a page, so no secret ever sits in a URL. Only a keyed hash is stored (six digits
could be brute-forced offline from a plain hash), a code lives for a few minutes, and it is burned after
a handful of wrong guesses.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.email_code import EmailCode
from app.models.user import User

VERIFY_EMAIL = "verify_email"
# A purpose label, not a password.
RESET_PASSWORD = "reset_password"  # nosec B105
DELETE_ACCOUNT = "delete_account"

MAX_ATTEMPTS = 5
RESEND_SECONDS = 60


def _hash(user_id: int, purpose: str, code: str) -> str:
    return hmac.new(
        settings.secret_key.encode(),
        f"{purpose}:{user_id}:{code}".encode(),
        hashlib.sha256,
    ).hexdigest()


def _row(db: Session, user: User, purpose: str) -> EmailCode | None:
    return db.scalar(
        select(EmailCode).where(EmailCode.user_id == user.id, EmailCode.purpose == purpose)
    )


def issue(db: Session, user: User, purpose: str) -> str | None:
    """Replace any earlier code and return the new one, or None when one was sent under a minute ago.

    Only adds to the caller's session; the caller commits.
    """
    now = datetime.utcnow()
    existing = _row(db, user, purpose)

    if existing is not None:
        if existing.created_at > now - timedelta(seconds=RESEND_SECONDS):
            return None
        db.delete(existing)
        db.flush()

    code = f"{secrets.randbelow(1_000_000):06d}"

    db.add(
        EmailCode(
            user_id=user.id,
            purpose=purpose,
            code_hash=_hash(user.id, purpose, code),
            expires_at=now + timedelta(minutes=settings.email_code_minutes),
            attempts=0,
            created_at=now,
        )
    )

    return code


def redeem(db: Session, user: User, purpose: str, code: str) -> bool:
    """True when the code is right; it is then used up (the caller commits along with what it unlocked).

    A wrong guess is counted and committed here, so the limit holds even though the request fails.
    """
    row = _row(db, user, purpose)

    if row is None:
        return False

    if row.expires_at <= datetime.utcnow() or row.attempts >= MAX_ATTEMPTS:
        db.delete(row)
        db.commit()
        return False

    if hmac.compare_digest(row.code_hash, _hash(user.id, purpose, code)):
        db.delete(row)
        return True

    row.attempts += 1

    if row.attempts >= MAX_ATTEMPTS:
        db.delete(row)

    db.commit()
    return False


def delete_expired(db: Session) -> None:
    db.execute(delete(EmailCode).where(EmailCode.expires_at <= datetime.utcnow()))
