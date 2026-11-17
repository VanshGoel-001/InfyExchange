"""A member's own data: a downloadable copy, and deleting the account.

Both only ever involve the member's own information. The copy never contains another member's email, phone
number or name, or anything another member wrote. Deleting is done row by row in code instead of leaning on the
database's ON DELETE rules, so it behaves the same on PostgreSQL and on SQLite (which does not enforce them).
"""

import logging
from datetime import datetime

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.email_code import EmailCode
from app.models.failed_email import FailedEmail
from app.models.idempotency_key import IdempotencyKey
from app.models.interest import Interest
from app.models.listing import Listing
from app.models.listing_report import ListingReport
from app.models.need_offer import NeedOffer
from app.models.message import Message
from app.models.need import Need
from app.models.notification import Notification
from app.models.phone_history import PhoneHistory
from app.models.removal import Removal
from app.models.report import Report
from app.models.user import User
from app.models.user_block import UserBlock
from app.services import categories
from app.services.cloudinary import delete_image
from app.services.notify import notify
from app.services.removals import open_enquirer_ids, record_listing_removal, record_need_removal
from app.utils.enums import RemovalReason

logger = logging.getLogger(__name__)


def _iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def export_member(db: Session, user: User) -> dict:
    """Everything the member put on the site, as plain data they can keep."""
    listings = db.scalars(select(Listing).where(Listing.owner_id == user.id).order_by(Listing.id)).all()
    needs = db.scalars(select(Need).where(Need.user_id == user.id).order_by(Need.id)).all()
    sent = db.scalars(select(Interest).where(Interest.interested_user_id == user.id).order_by(Interest.id)).all()
    received = db.scalars(
        select(Interest).join(Listing, Listing.id == Interest.listing_id).where(Listing.owner_id == user.id).order_by(Interest.id)
    ).all()
    mine = db.scalars(select(Message).where(Message.sender_id == user.id).order_by(Message.id)).all()
    history = db.scalars(select(PhoneHistory).where(PhoneHistory.user_id == user.id).order_by(PhoneHistory.id)).all()

    return {
        "exported_at": datetime.utcnow().isoformat(),
        "note": (
            "This is the information you gave InfyExchange. It leaves out other members' names, email addresses, "
            "phone numbers and messages."
        ),
        "profile": {
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "role": user.role.value if user.role else None,
            "joining_date": _iso(user.joining_date),
            "created_at": _iso(user.created_at),
            "email_confirmed": user.email_verified_at is not None,
            "daily_email": user.digest_opt_in,
            "has_password": user.password_hash is not None,
            "signs_in_with_google": user.google_sub is not None,
            "photo": user.avatar_url,
        },
        "phone_history": [
            {"from": row.old_phone, "to": row.new_phone, "changed_at": _iso(row.changed_at)} for row in history
        ],
        "listings": [
            {
                "title": item.title,
                "brand": item.brand,
                "category": categories.slug_of(item),
                "type": item.listing_type.value,
                "price": item.price,
                "condition": item.condition.value,
                "pickup": item.location,
                "description": item.description,
                "status": item.status.value,
                "posted_at": _iso(item.created_at),
                "photos": [image.image_url for image in item.images],
            }
            for item in listings
        ],
        "needs": [
            {
                "title": item.title,
                "category": categories.slug_of(item),
                "type": item.need_type.value,
                "budget": item.budget,
                "duration": item.duration,
                "location": item.location,
                "description": item.description,
                "status": item.status.value,
                "posted_at": _iso(item.created_at),
            }
            for item in needs
        ],
        "enquiries_sent": [
            {
                "listing": row.listing.title if row.listing else None,
                "message": row.message,
                "status": row.status.value,
                "sent_at": _iso(row.created_at),
            }
            for row in sent
        ],
        "enquiries_received": [
            {"listing": row.listing.title if row.listing else None, "status": row.status.value, "received_at": _iso(row.created_at)}
            for row in received
        ],
        "messages_you_wrote": [{"text": row.body, "sent_at": _iso(row.created_at)} for row in mine],
    }


def last_admin(db: Session, user: User) -> bool:
    """True when this member is the only active admin: deleting them would leave nobody to run the site."""
    if not user.is_admin:
        return False
    others = db.scalar(
        select(User.id).where(User.is_admin.is_(True), User.is_active.is_(True), User.id != user.id).limit(1)
    )
    return others is None


def delete_member(db: Session, user: User) -> None:
    """Remove the member and everything of theirs. Records that outlive them (removals, the Admin log) lose the link to them."""
    uid, email = user.id, user.email

    files: list[str] = [user.avatar_public_id] if user.avatar_public_id else []

    for listing in db.scalars(select(Listing).where(Listing.owner_id == uid)).all():
        # The people waiting on this listing are told, as when an owner deletes it.
        for buyer_id in open_enquirer_ids(db, listing.id):
            notify(db, buyer_id, "enquiry_closed", "A listing you asked about is no longer available.", listing_title=listing.title)
        files.extend(image.cloudinary_public_id for image in listing.images)
        record_listing_removal(db, listing, RemovalReason.OWNER_DELETED)
        db.delete(listing)

    for need in db.scalars(select(Need).where(Need.user_id == uid)).all():
        record_need_removal(db, need, RemovalReason.OWNER_DELETED)
        db.delete(need)

    # Enquiries the member sent (their chat messages go with them).
    for interest in db.scalars(select(Interest).where(Interest.interested_user_id == uid)).all():
        db.delete(interest)

    db.flush()

    db.execute(delete(Message).where(Message.sender_id == uid))
    db.execute(delete(Notification).where(Notification.user_id == uid))
    db.execute(update(Notification).where(Notification.actor_id == uid).values(actor_id=None))
    db.execute(delete(Report).where(or_(Report.reporter_id == uid, Report.reported_user_id == uid)))
    db.execute(delete(UserBlock).where(or_(UserBlock.blocker_id == uid, UserBlock.blocked_id == uid)))
    db.execute(delete(EmailCode).where(EmailCode.user_id == uid))
    db.execute(delete(ListingReport).where(ListingReport.reporter_id == uid))
    db.execute(delete(NeedOffer).where(NeedOffer.offerer_id == uid))
    db.execute(update(ListingReport).where(ListingReport.resolved_by_id == uid).values(resolved_by_id=None))
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.user_id == uid))
    db.execute(delete(PhoneHistory).where(PhoneHistory.user_id == uid))
    # A failed email holds the address and the message: delete the ones to or from this member.
    db.execute(delete(FailedEmail).where(or_(FailedEmail.to_email == email, FailedEmail.reply_to_email == email)))
    db.execute(update(AuditLog).where(AuditLog.actor_id == uid).values(actor_id=None))
    db.execute(update(Removal).where(Removal.owner_id == uid).values(owner_id=None))
    db.execute(update(Removal).where(Removal.removed_by_id == uid).values(removed_by_id=None))

    db.delete(user)
    db.commit()
    categories.invalidate_counts()

    # After the commit: a Cloudinary hiccup must not undo a deletion the member asked for.
    for public_id in files:
        try:
            delete_image(public_id)
        except Exception:
            logger.exception("Could not delete image %s", public_id)
