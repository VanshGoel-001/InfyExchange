import json
import logging
from datetime import datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_admin
from app.models.audit_log import AuditLog
from app.models.category import Category
from app.models.listing_report import ListingReport
from app.schemas.offer import ListingReportDecision
from app.models.failed_email import FailedEmail
from app.models.interest import Interest
from app.models.listing import Listing
from app.models.need import Need
from app.models.pickup_area import PickupArea
from app.models.food_court import FoodCourt
from app.schemas.food_court import FoodCourtAdminResponse, FoodCourtCreate, FoodCourtUpdate
from app.models.removal import Removal
from app.models.report import Report
from app.models.user import User
from app.schemas.pickup_area import (
    PickupAreaAdminResponse,
    PickupAreaCreate,
    PickupAreaUpdate,
)
from app.schemas.category import CategoryChange, CategoryCreate, CategoryMerge, CategoryUpdate
from app.schemas.listing import HeroPin
from app.schemas.removal import AdminRemoval
from app.routers.listings import HERO_SLOTS, pinned_hero_query
from app.services import categories, email_service
from app.services.cloudinary import delete_image
from app.services.notify import notify, short
from app.services.rate_limit import admin_limiter, rate_limit_dependency
from app.services.removals import open_enquirer_ids, record_listing_removal, record_need_removal
from app.utils.enums import InterestStatus, ListingStatus, NeedStatus, RemovalReason
from app.utils.ids import PathId
from app.utils.search import contains

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin"],
    dependencies=[
        Depends(get_current_admin),
        Depends(rate_limit_dependency(
            admin_limiter,
            "admin",
            "Too many admin requests. Please slow down.",
        )),
    ],
)


def log_admin_action(
    db: Session,
    actor_id: int,
    action: str,
    target_type: str,
    target_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Record an immutable audit log entry for privileged admin actions."""
    try:
        log_entry = AuditLog(
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else None,
            ip_address=ip_address,
            details=json.dumps(details) if details else None,
            created_at=datetime.utcnow(),
        )
        db.add(log_entry)
        db.flush()
    except Exception as exc:
        logger.error(f"Failed to record audit log: {exc}")


class AdminStats(BaseModel):
    total_users: int
    active_users: int
    total_listings: int
    active_listings: int
    total_needs: int
    active_needs: int
    total_interests: int
    accepted_interests: int
    pending_interests: int = 0
    rejected_interests: int = 0
    total_reports: int = 0
    open_listing_reports: int = 0
    failed_emails: int = 0


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: int | None
    actor_name: str | None = None
    action: str
    target_type: str
    target_id: str | None
    ip_address: str | None
    details: str | None
    created_at: datetime


class UpdateUserStatusRequest(BaseModel):
    is_active: bool | None = None
    is_admin: bool | None = None


@router.get("/stats", response_model=AdminStats)
def get_admin_stats(db: Session = Depends(get_db)):
    total_users = db.scalar(select(func.count(User.id))) or 0
    active_users = db.scalar(select(func.count(User.id)).where(User.is_active == True)) or 0

    total_listings = db.scalar(select(func.count(Listing.id))) or 0
    active_listings = (
        db.scalar(select(func.count(Listing.id)).where(Listing.status == ListingStatus.ACTIVE)) or 0
    )

    total_needs = db.scalar(select(func.count(Need.id))) or 0
    active_needs = (
        db.scalar(select(func.count(Need.id)).where(Need.status == NeedStatus.ACTIVE)) or 0
    )

    total_interests = db.scalar(select(func.count(Interest.id))) or 0
    accepted_interests = (
        db.scalar(select(func.count(Interest.id)).where(Interest.status == InterestStatus.ACCEPTED))
        or 0
    )

    def interests_with(status: InterestStatus) -> int:
        return db.scalar(select(func.count(Interest.id)).where(Interest.status == status)) or 0

    return {
        "pending_interests": interests_with(InterestStatus.PENDING),
        "rejected_interests": interests_with(InterestStatus.REJECTED),
        "total_reports": db.scalar(select(func.count(Report.id))) or 0,
        "open_listing_reports": db.scalar(select(func.count(ListingReport.id)).where(ListingReport.status == "OPEN")) or 0,
        "failed_emails": db.scalar(select(func.count(FailedEmail.id))) or 0,
        "total_users": total_users,
        "active_users": active_users,
        "total_listings": total_listings,
        "active_listings": active_listings,
        "total_needs": total_needs,
        "active_needs": active_needs,
        "total_interests": total_interests,
        "accepted_interests": accepted_interests,
    }


@router.get("/users")
def get_all_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    search: str | None = None,
    status: Literal["active", "deactivated"] | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(User).order_by(desc(User.created_at))
    if status:
        stmt = stmt.where(User.is_active.is_(status == "active"))
    if search:
        term = search.strip()
        stmt = stmt.where(contains(User.name, term) | contains(User.email, term))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(stmt.offset(skip).limit(limit)).all()

    return {
        "total": total,
        "items": [
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "phone": u.phone,
                "role": u.role,
                "is_admin": u.is_admin,
                "is_active": u.is_active,
                "joining_date": str(u.joining_date) if u.joining_date else None,
                "created_at": u.created_at,
            }
            for u in users
        ],
    }


@router.patch("/users/{user_id}")
def update_user_status(
    user_id: PathId,
    payload: UpdateUserStatusRequest,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target_user = db.get(User, user_id)
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found")

    if target_user.id == current_admin.id and payload.is_admin is False:
        raise HTTPException(status_code=400, detail="Cannot revoke your own admin rights.")

    if target_user.id == current_admin.id and payload.is_active is False:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own account.")

    changes = {}
    if payload.is_active is not None and payload.is_active != target_user.is_active:
        changes["is_active"] = {"from": target_user.is_active, "to": payload.is_active}
        target_user.is_active = payload.is_active

        # A deactivated member's photo is removed (the file and the link), like a removed listing's photos.
        if not payload.is_active and target_user.avatar_public_id:
            try:
                delete_image(target_user.avatar_public_id)
            except Exception:
                logger.exception("Could not delete avatar %s", target_user.avatar_public_id)
            target_user.avatar_url = None
            target_user.avatar_public_id = None

    if payload.is_admin is not None and payload.is_admin != target_user.is_admin:
        changes["is_admin"] = {"from": target_user.is_admin, "to": payload.is_admin}
        target_user.is_admin = payload.is_admin

    if changes:
        log_admin_action(
            db=db,
            actor_id=current_admin.id,
            action="UPDATE_USER",
            target_type="USER",
            target_id=str(user_id),
            ip_address=request.client.host if request.client else None,
            details={"email": target_user.email, "changes": changes},
        )
        db.commit()

    return {"message": "User updated successfully", "user_id": user_id}


@router.get("/listings")
def get_all_listings(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    status_filter: ListingStatus | None = None,
    review: Literal["due"] | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    # Listings never expire on their own. One older than the review period is "due for review":
    # an admin decides whether it stays. Counted from created_at, never from expires_at.
    review_before = datetime.utcnow() - timedelta(days=settings.listing_expiry_days)

    stmt = select(Listing).options(joinedload(Listing.owner), selectinload(Listing.images))

    if review == "due":
        stmt = stmt.where(Listing.created_at <= review_before).order_by(Listing.created_at)
    else:
        stmt = stmt.order_by(desc(Listing.created_at))

    if status_filter:
        stmt = stmt.where(Listing.status == status_filter)
    if search:
        stmt = stmt.where(contains(Listing.title, search.strip()))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    listings = db.scalars(stmt.offset(skip).limit(limit)).unique().all()

    return {
        "total": total,
        "items": [
            {
                "id": l.id,
                "title": l.title,
                "category": categories.slug_of(l),
                "listing_type": l.listing_type,
                "price": l.price,
                "status": l.status,
                "location": l.location,
                "owner_id": l.owner_id,
                "owner_name": l.owner.name if l.owner else "Unknown",
                "owner_email": l.owner.email if l.owner else "Unknown",
                "created_at": l.created_at,
                "review_due": l.created_at <= review_before,
                "image_count": len(l.images),
                # True only while the pin is shown (active, with a photo), so the button never claims a hidden pin.
                "hero_pinned": l.hero_pinned_at is not None and l.status == ListingStatus.ACTIVE and bool(l.images),
            }
            for l in listings
        ],
    }


@router.patch("/listings/{listing_id}/status")
def change_listing_status(
    listing_id: PathId,
    status: ListingStatus,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")

    old_status = listing.status
    listing.status = status

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="UPDATE_LISTING_STATUS",
        target_type="LISTING",
        target_id=str(listing_id),
        ip_address=request.client.host if request.client else None,
        details={"title": listing.title, "old_status": old_status, "new_status": status},
    )
    db.commit()
    categories.invalidate_counts()

    return {"message": "Listing status updated", "listing_id": listing_id, "status": status}


@router.post("/listings/{listing_id}/pin")
def pin_listing_to_hero(
    listing_id: PathId,
    request: Request,
    data: HeroPin | None = Body(None),
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    listing = db.scalar(select(Listing).options(selectinload(Listing.images)).where(Listing.id == listing_id))
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    # The hero shows photo cards of things that are still available.
    if listing.status != ListingStatus.ACTIVE or not listing.images:
        raise HTTPException(status_code=400, detail="Only an active listing with a photo can be pinned to the Home page.")

    shown = db.scalars(pinned_hero_query()).all()
    if any(pinned.id == listing.id for pinned in shown):
        return {"listing_id": listing.id, "hero_pinned": True}

    ip_address = request.client.host if request.client else None
    replace_id = data.replace_listing_id if data else None
    if replace_id is not None:
        replaced = next((pinned for pinned in shown if pinned.id == replace_id), None)
        if replaced is None:
            raise HTTPException(status_code=400, detail="That listing is not pinned to the Home page.")
        replaced.hero_pinned_at = None
        shown = [pinned for pinned in shown if pinned.id != replace_id]
        log_admin_action(db=db, actor_id=current_admin.id, action="UNPIN_LISTING_HERO", target_type="LISTING",
                         target_id=str(replaced.id), ip_address=ip_address, details={"title": replaced.title, "replaced_by": listing.id})
    # The admin chooses which pin gives way; nothing is replaced on its own.
    if len(shown) >= HERO_SLOTS:
        raise HTTPException(status_code=409, detail="Two listings are already pinned. Choose one to replace.")

    listing.hero_pinned_at = datetime.utcnow()
    log_admin_action(db=db, actor_id=current_admin.id, action="PIN_LISTING_HERO", target_type="LISTING",
                     target_id=str(listing.id), ip_address=ip_address, details={"title": listing.title})
    db.commit()
    return {"listing_id": listing.id, "hero_pinned": True}


@router.delete("/listings/{listing_id}/pin")
def unpin_listing_from_hero(
    listing_id: PathId,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.hero_pinned_at is not None:
        listing.hero_pinned_at = None
        log_admin_action(db=db, actor_id=current_admin.id, action="UNPIN_LISTING_HERO", target_type="LISTING",
                         target_id=str(listing.id), ip_address=request.client.host if request.client else None,
                         details={"title": listing.title})
        db.commit()
    return {"listing_id": listing.id, "hero_pinned": False}


@router.delete("/listings/{listing_id}")
def admin_delete_listing(
    listing_id: PathId,
    data: AdminRemoval,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")

    title = listing.title
    owner_id = listing.owner_id

    record_listing_removal(db, listing, RemovalReason.ADMIN_REMOVED, current_admin.id, data.reason)

    if owner_id != current_admin.id:
        notify(
            db,
            owner_id,
            "listing_removed_by_admin",
            f"Your listing \"{short(title)}\" was removed by an admin.",
            listing_title=title,
            detail=data.reason,
        )

    # Their enquiry is deleted with the listing, so there is no interest_id to point at.
    for user_id in open_enquirer_ids(db, listing.id):
        notify(
            db,
            user_id,
            "enquiry_closed",
            f"\"{short(title)}\" is no longer available.",
            listing_title=title,
        )

    for image in listing.images:
        try:
            delete_image(image.cloudinary_public_id)
        except Exception:
            logger.exception("Could not delete image %s", image.cloudinary_public_id)

    db.delete(listing)

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="DELETE_LISTING",
        target_type="LISTING",
        target_id=str(listing_id),
        ip_address=request.client.host if request.client else None,
        details={"title": title, "reason": data.reason},
    )
    db.commit()
    categories.invalidate_counts()

    return {"message": "Listing removed by admin", "listing_id": listing_id}


@router.get("/needs")
def get_all_needs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    status_filter: NeedStatus | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = (
        select(Need)
        .options(joinedload(Need.user))
        .order_by(desc(Need.created_at))
    )

    if status_filter:
        stmt = stmt.where(Need.status == status_filter)
    if search:
        stmt = stmt.where(contains(Need.title, search.strip()))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    needs = db.scalars(stmt.offset(skip).limit(limit)).all()

    return {
        "total": total,
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "category": categories.slug_of(n),
                "need_type": n.need_type,
                "budget": n.budget,
                "status": n.status,
                "location": n.location,
                "user_id": n.user_id,
                "user_name": n.user.name if n.user else "Unknown",
                "user_email": n.user.email if n.user else "Unknown",
                "created_at": n.created_at,
            }
            for n in needs
        ],
    }


@router.delete("/needs/{need_id}")
def admin_delete_need(
    need_id: PathId,
    data: AdminRemoval,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    need = db.get(Need, need_id)
    if not need:
        raise HTTPException(status_code=404, detail="Need not found")

    title = need.title
    owner_id = need.user_id

    record_need_removal(db, need, RemovalReason.ADMIN_REMOVED, current_admin.id, data.reason)

    if owner_id != current_admin.id:
        notify(
            db,
            owner_id,
            "need_removed_by_admin",
            f"Your need \"{short(title)}\" was removed by an admin.",
            listing_title=title,
            detail=data.reason,
        )

    db.delete(need)

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="DELETE_NEED",
        target_type="NEED",
        target_id=str(need_id),
        ip_address=request.client.host if request.client else None,
        details={"title": title, "reason": data.reason},
    )
    db.commit()

    return {"message": "Need removed by admin", "need_id": need_id}


@router.get("/removals")
def get_removals(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    kind: Literal["LISTING", "NEED"] | None = None,
    reason: RemovalReason | None = None,
    search: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db),
):
    """Listings and needs that are gone, newest first: what, whose, who removed it, when and why.

    Read-only, so nothing to audit. The record is kept for `removal_retention_days`.
    """

    owner = aliased(User)
    remover = aliased(User)

    stmt = (
        select(Removal, owner.name, remover.name)
        .outerjoin(owner, owner.id == Removal.owner_id)
        .outerjoin(remover, remover.id == Removal.removed_by_id)
    )

    if kind:
        stmt = stmt.where(Removal.kind == kind)
    if reason:
        stmt = stmt.where(Removal.reason == reason.value)
    if search and search.strip():
        term = search.strip()
        stmt = stmt.where(contains(Removal.title, term) | contains(owner.name, term))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(desc(Removal.created_at), desc(Removal.id)).offset(skip).limit(limit)
    ).all()

    return {
        "total": total,
        "items": [
            {
                "id": removal.id,
                "kind": removal.kind,
                "item_id": removal.item_id,
                "title": removal.title,
                "category": removal.category,
                "item_type": removal.item_type,
                "amount": removal.amount,
                "owner_id": removal.owner_id,
                "owner_name": owner_name,
                "removed_by_id": removal.removed_by_id,
                "removed_by_name": remover_name,
                "reason": removal.reason,
                "note": removal.note,
                "created_at": removal.created_at,
            }
            for removal, owner_name, remover_name in rows
        ],
    }


@router.get("/audit-logs")
def get_audit_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = (
        select(AuditLog)
        .options(joinedload(AuditLog.actor))
        .order_by(desc(AuditLog.created_at))
    )
    total = db.scalar(select(func.count(AuditLog.id))) or 0
    logs = db.scalars(stmt.offset(skip).limit(limit)).all()

    return {
        "total": total,
        "items": [
            {
                "id": log.id,
                "actor_id": log.actor_id,
                "actor_name": log.actor.name if log.actor else "System",
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "ip_address": log.ip_address,
                "details": log.details,
                "created_at": log.created_at,
            }
            for log in logs
        ],
    }


@router.get("/reports")
def get_reports(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Chat reports filed by users, newest first. Read-only, so nothing to audit."""

    reporter = aliased(User)
    reported = aliased(User)

    total = db.scalar(select(func.count(Report.id))) or 0

    rows = db.execute(
        select(Report, reporter, reported, Listing.title)
        .join(reporter, reporter.id == Report.reporter_id)
        .join(reported, reported.id == Report.reported_user_id)
        .outerjoin(Interest, Interest.id == Report.interest_id)
        .outerjoin(Listing, Listing.id == Interest.listing_id)
        .order_by(desc(Report.created_at))
        .offset(skip)
        .limit(limit)
    ).all()

    return {
        "total": total,
        "items": [
            {
                "id": report.id,
                "reporter_name": reporter_user.name,
                "reported_user_id": reported_user.id,
                "reported_name": reported_user.name,
                "reported_email": reported_user.email,
                "listing_title": listing_title,
                "reason": report.reason,
                "created_at": report.created_at,
            }
            for report, reporter_user, reported_user, listing_title in rows
        ],
    }


@router.get("/failed-emails")
def get_failed_emails(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Emails the provider could not deliver, waiting for an admin to retry or discard them."""

    total = db.scalar(select(func.count(FailedEmail.id))) or 0
    rows = db.scalars(
        select(FailedEmail)
        .order_by(desc(FailedEmail.created_at))
        .offset(skip)
        .limit(limit)
    ).all()

    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "to_email": row.to_email,
                "subject": row.subject,
                "error": row.error,
                "attempts": row.attempts,
                "created_at": row.created_at,
                "last_attempt_at": row.last_attempt_at,
            }
            for row in rows
        ],
    }


@router.post("/failed-emails/{email_id}/retry")
async def retry_failed_email(
    email_id: PathId,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    record = db.get(FailedEmail, email_id)
    if not record:
        raise HTTPException(status_code=404, detail="Email not found")

    adapter = email_service.get_adapter()

    # With no provider configured the console adapter would "succeed" and the
    # row would be deleted without anything having been delivered.
    if isinstance(adapter, email_service.ConsoleEmailAdapter):
        raise HTTPException(
            status_code=409,
            detail="Email sending is not configured on this server, so there is nothing to retry.",
        )

    message = email_service.EmailMessage(
        to_email=record.to_email,
        to_name=record.to_name,
        subject=record.subject,
        html=record.html,
        reply_to_email=record.reply_to_email,
        reply_to_name=record.reply_to_name,
    )

    ip_address = request.client.host if request.client else None

    try:
        await adapter.send(message)
    except Exception as exc:
        logger.exception("Retry of failed email %s failed again.", email_id)

        record.attempts += 1
        record.last_attempt_at = datetime.utcnow()
        record.error = f"{type(exc).__name__}: {exc}"[:300]

        log_admin_action(
            db=db,
            actor_id=current_admin.id,
            action="RETRY_EMAIL",
            target_type="EMAIL",
            target_id=str(email_id),
            ip_address=ip_address,
            details={"subject": record.subject, "result": "failed"},
        )
        db.commit()

        raise HTTPException(
            status_code=502,
            detail="The email provider did not accept it again. Check the provider settings, then retry or discard.",
        ) from exc

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="RETRY_EMAIL",
        target_type="EMAIL",
        target_id=str(email_id),
        ip_address=ip_address,
        details={"subject": record.subject, "result": "sent"},
    )
    db.delete(record)
    db.commit()

    return {"message": "Email sent", "email_id": email_id}


@router.delete("/failed-emails/{email_id}")
def discard_failed_email(
    email_id: PathId,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    record = db.get(FailedEmail, email_id)
    if not record:
        raise HTTPException(status_code=404, detail="Email not found")

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="DISCARD_EMAIL",
        target_type="EMAIL",
        target_id=str(email_id),
        ip_address=request.client.host if request.client else None,
        details={"subject": record.subject},
    )
    db.delete(record)
    db.commit()

    return {"message": "Email discarded", "email_id": email_id}


def _clean_area_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if len(cleaned) < 2:
        raise HTTPException(
            status_code=422,
            detail="name: needs at least 2 characters, not counting spaces",
        )
    return cleaned


def _area_name_taken(db: Session, name: str, except_id: int | None = None) -> bool:
    query = select(PickupArea.id).where(func.lower(PickupArea.name) == name.lower())
    if except_id is not None:
        query = query.where(PickupArea.id != except_id)
    return db.scalar(query) is not None


@router.get("/pickup-areas", response_model=list[PickupAreaAdminResponse])
def admin_list_pickup_areas(db: Session = Depends(get_db)):
    return db.scalars(
        select(PickupArea).order_by(PickupArea.sort_order, PickupArea.name)
    ).all()


@router.post(
    "/pickup-areas",
    response_model=PickupAreaAdminResponse,
    status_code=201,
)
def admin_create_pickup_area(
    data: PickupAreaCreate,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    name = _clean_area_name(data.name)
    if _area_name_taken(db, name):
        raise HTTPException(status_code=409, detail="A pickup area with that name already exists")

    area = PickupArea(
        name=name,
        has_blocks=data.has_blocks,
        is_active=True,
        sort_order=(db.scalar(select(func.max(PickupArea.sort_order))) or 0) + 1,
    )
    db.add(area)
    db.flush()

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="CREATE_PICKUP_AREA",
        target_type="PICKUP_AREA",
        target_id=str(area.id),
        ip_address=request.client.host if request.client else None,
        details={"name": name, "has_blocks": data.has_blocks},
    )
    db.commit()
    db.refresh(area)
    return area


@router.patch("/pickup-areas/{area_id}", response_model=PickupAreaAdminResponse)
def admin_update_pickup_area(
    area_id: PathId,
    data: PickupAreaUpdate,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    area = db.get(PickupArea, area_id)
    if not area:
        raise HTTPException(status_code=404, detail="Pickup area not found")

    changes: dict[str, Any] = {}

    if data.name is not None:
        name = _clean_area_name(data.name)
        if _area_name_taken(db, name, except_id=area.id):
            raise HTTPException(status_code=409, detail="A pickup area with that name already exists")
        if name != area.name:
            changes["name"] = {"old": area.name, "new": name}
            area.name = name

    if data.has_blocks is not None and data.has_blocks != area.has_blocks:
        changes["has_blocks"] = {"old": area.has_blocks, "new": data.has_blocks}
        area.has_blocks = data.has_blocks

    if data.is_active is not None and data.is_active != area.is_active:
        changes["is_active"] = {"old": area.is_active, "new": data.is_active}
        area.is_active = data.is_active

    if "name" in changes or "has_blocks" in changes:
        # The display text on existing listings must follow a rename; a block number only
        # shows while the area still has blocks.
        for listing in db.scalars(select(Listing).where(Listing.pickup_area_id == area.id)):
            show_block = listing.block_no if area.has_blocks else None
            listing.location = f"{area.name} - {show_block}" if show_block else area.name

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="UPDATE_PICKUP_AREA",
        target_type="PICKUP_AREA",
        target_id=str(area.id),
        ip_address=request.client.host if request.client else None,
        details={"area": area.name, "changes": changes},
    )
    db.commit()
    db.refresh(area)
    return area


# --- Food courts ------------------------------------------------------------


def _court_name(db: Session, name: str, except_id: int | None = None) -> str:
    name = " ".join(name.split())
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="name: needs at least 2 characters, not counting spaces")
    taken = db.scalar(select(FoodCourt.id).where(func.lower(FoodCourt.name) == name.lower(), FoodCourt.id != (except_id or 0)))
    if taken:
        raise HTTPException(status_code=409, detail="A food court with that name already exists")
    return name


@router.get("/food-courts", response_model=list[FoodCourtAdminResponse])
def admin_list_food_courts(db: Session = Depends(get_db)):
    return db.scalars(select(FoodCourt).order_by(FoodCourt.is_active.desc(), FoodCourt.name)).all()


@router.post("/food-courts", response_model=FoodCourtAdminResponse, status_code=201)
def admin_create_food_court(
    data: FoodCourtCreate,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    court = FoodCourt(
        name=_court_name(db, data.name),
        location=(data.location or "").strip() or None,
        walk_minutes=data.walk_minutes,
        note=(data.note or "").strip() or None,
        is_active=True,
    )
    court.hours = data.hours
    db.add(court)
    db.flush()
    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="CREATE_FOOD_COURT",
        target_type="FOOD_COURT",
        target_id=str(court.id),
        ip_address=request.client.host if request.client else None,
        details={"name": court.name},
    )
    db.commit()
    db.refresh(court)
    return court


@router.patch("/food-courts/{court_id}", response_model=FoodCourtAdminResponse)
def admin_update_food_court(
    court_id: PathId,
    data: FoodCourtUpdate,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    court = db.get(FoodCourt, court_id)
    if not court:
        raise HTTPException(status_code=404, detail="Food court not found")

    changes: list[str] = []
    for field in data.model_fields_set:
        value = getattr(data, field)
        # Only the optional ones may be cleared; the rest keep their value when sent as null.
        if value is None and field not in ("location", "walk_minutes", "note"):
            continue
        if field == "name":
            value = _court_name(db, value, except_id=court.id)
        elif field in ("location", "note"):
            value = (value or "").strip() or None
        if value != getattr(court, field):
            setattr(court, field, value)
            changes.append(field)

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="UPDATE_FOOD_COURT",
        target_type="FOOD_COURT",
        target_id=str(court.id),
        ip_address=request.client.host if request.client else None,
        details={"court": court.name, "changed": changes},
    )
    db.commit()
    db.refresh(court)
    return court


# --- Categories -------------------------------------------------------------


def _category_row(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    return category


def _category_payload(category: Category, listing_counts: dict, need_counts: dict) -> dict:
    return {
        "id": category.id,
        "slug": category.slug,
        "label": category.label,
        "icon": category.icon,
        "parent_id": category.parent_id,
        "applies_to": category.applies_to,
        "keywords": category.keywords or "",
        "sort_order": category.sort_order,
        "is_active": category.is_active,
        "listings": listing_counts.get(category.slug, 0),
        "needs": need_counts.get(category.slug, 0),
    }


def _usage(db: Session) -> tuple[dict, dict]:
    listings = dict(db.execute(select(Listing.category_slug, func.count(Listing.id)).group_by(Listing.category_slug)).all())
    needs = dict(db.execute(select(Need.category_slug, func.count(Need.id)).group_by(Need.category_slug)).all())
    return listings, needs


def _siblings(parent_id: int | None):
    return Category.parent_id == parent_id if parent_id is not None else Category.parent_id.is_(None)


@router.get("/categories")
def admin_list_categories(db: Session = Depends(get_db)):
    """Every category, hidden ones included: each main category followed by its subcategories, in display order."""
    listings, needs = _usage(db)
    rows = db.scalars(select(Category).order_by(Category.sort_order, Category.id)).all()

    ordered = []
    for main in (row for row in rows if row.parent_id is None):
        ordered.append(main)
        ordered.extend(row for row in rows if row.parent_id == main.id)

    return [_category_payload(row, listings, needs) for row in ordered]


@router.post("/categories", status_code=201)
def admin_create_category(
    data: CategoryCreate,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    parent = None

    if data.parent_id is not None:
        parent = _category_row(db, data.parent_id)
        if parent.parent_id is not None:
            raise HTTPException(status_code=422, detail="parent_id: Choose a main category")

    same_name = db.scalar(
        select(Category.id).where(_siblings(data.parent_id), func.lower(Category.label) == data.label.lower())
    )
    if same_name is not None:
        raise HTTPException(status_code=409, detail="A category with that name already exists here")

    last = db.scalar(select(func.max(Category.sort_order)).where(_siblings(data.parent_id))) or 0

    category = Category(
        slug=categories.unique_slug(db, data.label),
        label=data.label,
        icon=data.icon or (parent.icon if parent else "package"),
        parent_id=data.parent_id,
        applies_to=data.applies_to,
        keywords=data.keywords,
        sort_order=last + 1,
        is_active=True,
    )
    db.add(category)
    db.flush()

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="CREATE_CATEGORY",
        target_type="CATEGORY",
        target_id=str(category.id),
        ip_address=request.client.host if request.client else None,
        details={"name": category.label, "under": parent.label if parent else None},
    )
    db.commit()
    db.refresh(category)
    categories.invalidate()

    return _category_payload(category, {}, {})


@router.patch("/categories/{category_id}")
def admin_update_category(
    category_id: PathId,
    data: CategoryUpdate,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    category = _category_row(db, category_id)
    changes: dict[str, Any] = {}

    if data.label is not None and data.label != category.label:
        changes["name"] = {"old": category.label, "new": data.label}
        category.label = data.label

    if data.icon is not None and data.icon != category.icon:
        changes["icon"] = data.icon
        category.icon = data.icon

    if data.keywords is not None and data.keywords != (category.keywords or None):
        changes["keywords"] = True
        category.keywords = data.keywords

    if data.applies_to is not None and data.applies_to != category.applies_to:
        changes["applies_to"] = data.applies_to
        category.applies_to = data.applies_to

    if data.is_active is not None and data.is_active != category.is_active:
        changes["is_active"] = data.is_active
        category.is_active = data.is_active

    if data.parent_id is not None and data.parent_id != category.parent_id:
        # Only a subcategory moves, and only under a main category: the tree never gets a third level.
        target = _category_row(db, data.parent_id)
        if category.parent_id is None or target.parent_id is not None:
            raise HTTPException(status_code=422, detail="parent_id: A subcategory can only move under a main category")
        changes["moved_under"] = target.label
        category.parent_id = target.id

    if data.move is not None:
        siblings = db.scalars(
            select(Category).where(_siblings(category.parent_id)).order_by(Category.sort_order, Category.id)
        ).all()
        # Renumber first, so equal or gapped orders cannot make a swap do nothing.
        for position, sibling in enumerate(siblings, start=1):
            sibling.sort_order = position
        index = next(i for i, sibling in enumerate(siblings) if sibling.id == category.id)
        other = index - 1 if data.move == "up" else index + 1
        if 0 <= other < len(siblings):
            siblings[index].sort_order, siblings[other].sort_order = siblings[other].sort_order, siblings[index].sort_order
            changes["moved"] = data.move

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="UPDATE_CATEGORY",
        target_type="CATEGORY",
        target_id=str(category.id),
        ip_address=request.client.host if request.client else None,
        details={"name": category.label, "category_changes": changes},
    )
    db.commit()
    db.refresh(category)
    categories.invalidate()

    listings, needs = _usage(db)
    return _category_payload(category, listings, needs)


@router.post("/categories/{category_id}/merge")
def admin_merge_category(
    category_id: PathId,
    data: CategoryMerge,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Move everything in one subcategory into another, then hide the emptied one. A category in use is never deleted."""
    source = _category_row(db, category_id)
    target = _category_row(db, data.into_id)

    if source.id == target.id or source.parent_id is None or target.parent_id is None:
        raise HTTPException(status_code=422, detail="Choose two different subcategories")

    legacy = categories.legacy_enum(target.slug)

    moved_listings = db.execute(
        update(Listing).where(Listing.category_slug == source.slug).values(category_slug=target.slug, category=legacy)
    ).rowcount
    moved_needs = db.execute(
        update(Need).where(Need.category_slug == source.slug).values(category_slug=target.slug, category=legacy)
    ).rowcount

    source.is_active = False

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="MERGE_CATEGORY",
        target_type="CATEGORY",
        target_id=str(source.id),
        ip_address=request.client.host if request.client else None,
        details={"name": source.label, "into": target.label, "listings": moved_listings, "needs": moved_needs},
    )
    db.commit()
    categories.invalidate()

    return {"message": "Merged", "listings": moved_listings, "needs": moved_needs}


def _change_item_category(db: Session, item, kind: str, value: str, request: Request, admin: User):
    chosen = categories.resolve_for_post(db, value, kind)
    before = categories.slug_of(item)

    item.category_slug = chosen.slug
    item.category = categories.legacy_enum(chosen.slug)

    log_admin_action(
        db=db,
        actor_id=admin.id,
        action=f"UPDATE_{kind}_CATEGORY",
        target_type=kind,
        target_id=str(item.id),
        ip_address=request.client.host if request.client else None,
        details={"title": item.title, "category_from": before, "category_to": chosen.slug},
    )
    db.commit()
    categories.invalidate()

    return {"message": "Category changed", "category": chosen.slug}


@router.patch("/listings/{listing_id}/category")
def admin_change_listing_category(
    listing_id: PathId,
    data: CategoryChange,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Owners cannot change a category after posting; an admin can put a listing on the right shelf."""
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return _change_item_category(db, listing, "LISTING", data.category, request, current_admin)


@router.patch("/needs/{need_id}/category")
def admin_change_need_category(
    need_id: PathId,
    data: CategoryChange,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    need = db.get(Need, need_id)
    if not need:
        raise HTTPException(status_code=404, detail="Need not found")
    return _change_item_category(db, need, "NEED", data.category, request, current_admin)


# --- Reports about listings ---------------------------------------------------


@router.get("/listing-reports")
def get_listing_reports(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status: Literal["OPEN", "RESOLVED", "DISMISSED"] | None = None,
    db: Session = Depends(get_db),
):
    """Members' reports that a listing breaks the rules, open ones first. Read-only, so nothing to audit."""

    reporter = aliased(User)
    stmt = select(ListingReport, reporter.name).join(reporter, reporter.id == ListingReport.reporter_id)

    if status:
        stmt = stmt.where(ListingReport.status == status)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by((ListingReport.status != "OPEN"), desc(ListingReport.created_at)).offset(skip).limit(limit)
    ).all()

    return {
        "total": total,
        "items": [
            {
                "id": report.id,
                "listing_id": report.listing_id,
                "listing_title": report.listing_title,
                "reporter_name": name,
                "reason": report.reason,
                "status": report.status,
                "note": report.note,
                "created_at": report.created_at,
                "resolved_at": report.resolved_at,
            }
            for report, name in rows
        ],
    }


@router.patch("/listing-reports/{report_id}")
def decide_listing_report(
    report_id: PathId,
    data: ListingReportDecision,
    request: Request,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Mark a report resolved (something was done about it) or dismissed (nothing was wrong)."""

    report = db.get(ListingReport, report_id)

    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    if report.status != "OPEN":
        raise HTTPException(status_code=400, detail="This report was already decided")

    report.status = "RESOLVED" if data.action == "resolve" else "DISMISSED"
    report.note = data.note
    report.resolved_by_id = current_admin.id
    report.resolved_at = datetime.utcnow()

    log_admin_action(
        db=db,
        actor_id=current_admin.id,
        action="DECIDE_LISTING_REPORT",
        target_type="LISTING_REPORT",
        target_id=str(report.id),
        ip_address=request.client.host if request.client else None,
        details={"title": report.listing_title, "decision": report.status, "note": report.note},
    )
    db.commit()

    return {"message": f"Report {report.status.lower()}", "status": report.status}
