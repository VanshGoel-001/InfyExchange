"""A member's phone number: asked for inline on their first post or enquiry, never verified.

`require_phone` only changes the caller's session; the caller commits, so a request that fails for
another reason saves no number.
"""

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.phone_history import PhoneHistory
from app.models.user import User
from app.utils.phone import validate_indian_mobile

TAKEN = "That phone number is already used by another account"


def clean_phone(value: str) -> str:
    try:
        return validate_indian_mobile(value)
    except ValueError as exc:
        # "phone: ..." so the SPA shows it next to the phone field.
        raise HTTPException(status_code=422, detail=f"phone: {exc}")


def require_phone(db: Session, user: User, phone: str | None) -> None:
    """Posting and enquiring need a number on file. The first one is saved from the same request."""

    if user.phone:
        return

    if not phone or not phone.strip():
        raise HTTPException(
            status_code=422,
            detail="phone: Add your phone number so people can reach you",
        )

    number = clean_phone(phone)

    if db.scalar(select(User.id).where(User.phone == number, User.id != user.id)) is not None:
        raise HTTPException(status_code=409, detail=TAKEN)

    user.phone = number
    user.phone_updated_at = datetime.utcnow()
    db.add(PhoneHistory(user_id=user.id, old_phone=None, new_phone=number))

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=TAKEN)
