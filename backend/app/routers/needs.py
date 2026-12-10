from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_verified_email
from app.models.need import Need
from app.models.user import User
from app.schemas.need import NeedCreate, NeedResponse
from app.schemas.removal import OwnerRemoval
from app.services import categories, idempotency
from app.services.phone import require_phone
from app.services.removals import record_need_removal
from app.services.rate_limit import (
    client_key,
    create_limiter,
    read_limiter,
)
from app.utils.search import contains, word_filters
from app.utils.enums import (
    NeedStatus,
    NeedType,
    RemovalReason,
)
from app.utils.ids import PathId


router = APIRouter(
    prefix="/api/needs",
    tags=["Needs"],
)


def _serialize_need(need: Need) -> dict:
    return {
        "id": need.id,
        "user_id": need.user_id,
        "title": need.title,
        "category": categories.slug_of(need),
        "need_type": need.need_type,
        "duration": need.duration,
        "budget": need.budget,
        "location": need.location,
        "description": need.description,
        "status": need.status,
        "created_at": need.created_at,
        "expires_at": need.expires_at,
        "user_name": (
            need.user.name
            if need.user is not None
            else None
        ),
        "user_avatar_url": (
            need.user.avatar_url
            if need.user is not None
            else None
        ),
    }


@router.post(
    "",
    response_model=NeedResponse,
    status_code=201,
)
def create_need(
    data: NeedCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    idem = idempotency.begin(db, request, current_user, "need.create")

    if idem.replay_id is not None:
        replayed = db.get(Need, idem.replay_id)

        if replayed is None:
            raise idempotency.already_done()

        return _serialize_need(replayed)

    create_limiter.enforce(
        client_key(request, "create-need"),
        "Too many needs created. Please try again later.",
    )

    require_verified_email(current_user)
    require_phone(db, current_user, data.phone)

    # Checked before the duplicate guard, so a bad category is never answered with an earlier need.
    chosen = categories.resolve_for_post(db, data.category, "NEED")

    now = datetime.utcnow()

    duplicate = db.scalar(
        select(Need)
        .where(
            Need.user_id == current_user.id,
            Need.title == data.title.strip(),
            Need.need_type == data.need_type,
            Need.budget == data.budget,
            Need.location == data.location.strip(),
            Need.description == data.description.strip(),
            Need.created_at
            > now
            - timedelta(
                seconds=settings.duplicate_submission_window_seconds
            ),
        )
        .order_by(Need.created_at.desc())
        .limit(1)
    )

    if duplicate is not None:
        return _serialize_need(duplicate)

    need = Need(
        user_id=current_user.id,
        title=data.title.strip(),
        category=categories.legacy_enum(chosen.slug),
        category_slug=chosen.slug,
        need_type=data.need_type,
        duration=data.duration,
        budget=data.budget,
        location=data.location.strip(),
        description=data.description.strip(),
        status=NeedStatus.ACTIVE,
        created_at=now,
        expires_at=now + timedelta(
            days=settings.need_expiry_days
        ),
    )

    db.add(need)
    db.flush()
    idem.finish(need.id)
    db.commit()
    db.refresh(need)

    return _serialize_need(need)


@router.get(
    "",
    response_model=list[NeedResponse],
)
def get_needs(
    request: Request,
    search: str | None = Query(None),
    category: str | None = Query(None, max_length=40),
    need_type: NeedType | None = Query(None),
    location: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):

    read_limiter.enforce(
        client_key(request, "read-needs"),
        "Too many requests. Please slow down.",
    )

    query = select(Need).options(
        joinedload(Need.user)
    ).where(
        Need.status == NeedStatus.ACTIVE,
        Need.expires_at > datetime.utcnow(),
    )

    # Every word has to appear in the title, the description or the place.
    for word_filter in word_filters([Need.title, Need.description, Need.location], search):
        query = query.where(word_filter)

    if category:
        slugs = categories.filter_slugs(db, category)
        query = query.where(
            or_(
                Need.category_slug.in_(slugs),
                and_(
                    Need.category_slug.is_(None),
                    Need.category.in_(categories.legacy_codes_for(slugs)),
                ),
            )
        )

    if need_type:
        query = query.where(
            Need.need_type == need_type
        )

    if location:
        query = query.where(
            contains(Need.location, location)
        )

    query = (
        query
        .order_by(Need.created_at.desc())
        .offset(skip)
        .limit(limit)
    )

    needs = db.scalars(query).all()

    return [
        _serialize_need(need)
        for need in needs
    ]


@router.get(
    "/me",
    response_model=list[NeedResponse],
)
def get_my_needs(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = (
        select(Need)
        .options(joinedload(Need.user))
        .where(Need.user_id == current_user.id)
        .order_by(Need.created_at.desc())
        .offset(skip)
        .limit(limit)
    )

    needs = db.scalars(query).all()

    return [
        _serialize_need(need)
        for need in needs
    ]


@router.get(
    "/{need_id}",
    response_model=NeedResponse,
)
def get_need(
    need_id: PathId,
    db: Session = Depends(get_db),
):

    need = db.scalar(
        select(Need)
        .options(joinedload(Need.user))
        .where(Need.id == need_id)
    )

    if not need:
        raise HTTPException(
            status_code=404,
            detail="Need not found",
        )

    if (
        need.status == NeedStatus.ACTIVE
        and need.expires_at <= datetime.utcnow()
    ):
        raise HTTPException(
            status_code=404,
            detail="Need has expired",
        )

    return _serialize_need(need)


@router.delete(
    "/{need_id}",
)
def delete_need(
    need_id: PathId,
    data: OwnerRemoval | None = Body(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    need = db.get(Need, need_id)

    if not need:
        raise HTTPException(
            status_code=404,
            detail="Need not found",
        )

    if need.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only delete your own need",
        )

    record_need_removal(
        db,
        need,
        RemovalReason(data.reason) if data else RemovalReason.OWNER_DELETED,
        removed_by_id=current_user.id,
    )

    db.delete(need)
    db.commit()

    return {
        "message": "Need deleted successfully"
    }