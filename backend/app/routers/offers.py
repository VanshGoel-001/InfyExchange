from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user, require_verified_email
from app.models.interest import Interest
from app.models.listing import Listing
from app.models.need import Need
from app.models.need_offer import NeedOffer
from app.models.user import User
from app.schemas.offer import OfferCreate, OfferResponse
from app.services import email_service
from app.services.notify import is_blocked_between, notify, short
from app.services.rate_limit import action_limiter, client_key, create_limiter, user_key
from app.utils.enums import InterestStatus, ListingStatus, NeedStatus
from app.utils.ids import PathId

router = APIRouter(
    prefix="/api",
    tags=["Offers"],
)


def _present(offer: NeedOffer) -> dict:
    listing, need = offer.listing, offer.need
    first = min(listing.images, key=lambda image: image.id).image_url if listing.images else None
    return {
        "id": offer.id,
        "need_id": offer.need_id,
        "need_title": need.title,
        "listing_id": offer.listing_id,
        "listing_title": listing.title,
        "listing_price": listing.price,
        "listing_price_unit": listing.price_unit,
        "listing_image_url": first,
        "offerer_name": offer.offerer.name,
        "offerer_avatar_url": offer.offerer.avatar_url,
        "need_owner_name": need.user.name,
        "message": offer.message,
        "status": offer.status,
        "interest_id": offer.interest_id,
        "created_at": offer.created_at,
    }


def _with_parts(statement):
    return statement.options(
        joinedload(NeedOffer.listing).joinedload(Listing.images),
        joinedload(NeedOffer.need).joinedload(Need.user),
        joinedload(NeedOffer.offerer),
    )


def _load(db: Session, offer_id: int) -> NeedOffer:
    offer = db.scalars(_with_parts(select(NeedOffer).where(NeedOffer.id == offer_id))).unique().first()
    if offer is None:
        raise HTTPException(status_code=404, detail="Offer not found")
    return offer


@router.post("/needs/{need_id}/offers", response_model=OfferResponse, status_code=201)
def make_offer(
    need_id: PathId,
    data: OfferCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Offer one of your own listings to the person who asked for something."""

    create_limiter.enforce(client_key(request, "create-offer"), "Too many offers sent. Please try again later.")
    require_verified_email(current_user)

    need = db.get(Need, need_id)
    if need is None or need.status != NeedStatus.ACTIVE or need.expires_at <= datetime.utcnow():
        raise HTTPException(status_code=404, detail="Need not found")

    if need.user_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot offer something for your own need")

    listing = db.get(Listing, data.listing_id)
    if listing is None or listing.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only offer your own listings")

    if listing.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=400, detail="That listing is no longer available")

    # Deliberately vague: it must not tell the sender they were blocked.
    if is_blocked_between(db, need.user_id, current_user.id):
        raise HTTPException(status_code=403, detail="You cannot send an offer for this need.")

    offer = NeedOffer(
        need_id=need.id,
        listing_id=listing.id,
        offerer_id=current_user.id,
        message=data.message,
        status="PENDING",
        created_at=datetime.utcnow(),
    )
    db.add(offer)

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="You already offered this listing for this need")

    notify(
        db,
        need.user_id,
        "offer_received",
        f"{short(current_user.name)} offered \"{short(listing.title)}\" for your need.",
        actor_id=current_user.id,
        listing_title=listing.title,
        detail=need.title,
    )
    db.commit()

    background_tasks.add_task(
        email_service.send_offer_received,
        owner_name=need.user.name,
        owner_email=need.user.email,
        offerer_name=current_user.name,
        listing_title=listing.title,
        need_title=need.title,
    )

    return _present(_load(db, offer.id))


@router.get("/offers/received", response_model=list[OfferResponse])
def offers_on_my_needs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    statement = _with_parts(
        select(NeedOffer).join(Need, Need.id == NeedOffer.need_id).where(Need.user_id == current_user.id).order_by(NeedOffer.id.desc())
    )
    return [_present(offer) for offer in db.scalars(statement.limit(200)).unique().all()]


@router.get("/offers/sent", response_model=list[OfferResponse])
def offers_i_made(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    statement = _with_parts(select(NeedOffer).where(NeedOffer.offerer_id == current_user.id).order_by(NeedOffer.id.desc()))
    return [_present(offer) for offer in db.scalars(statement.limit(200)).unique().all()]


def _own_pending(db: Session, offer_id: int, user: User) -> NeedOffer:
    offer = _load(db, offer_id)

    if offer.need.user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the person who posted the need can answer an offer")

    if offer.status != "PENDING":
        raise HTTPException(status_code=400, detail="This offer was already answered")

    return offer


@router.patch("/offers/{offer_id}/accept", response_model=OfferResponse)
def accept_offer(
    offer_id: PathId,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Accepting opens the usual enquiry: a chat in which both people can then see each other's contact details."""

    action_limiter.enforce(user_key(current_user.id, "offer-answer"), "Too many requests. Please try again later.")
    offer = _own_pending(db, offer_id, current_user)
    listing = offer.listing

    # Either of them may have blocked the other since the offer was made; accepting would reveal contact details.
    if is_blocked_between(db, current_user.id, offer.offerer_id):
        raise HTTPException(status_code=403, detail="You can no longer accept this offer")

    if listing.status != ListingStatus.ACTIVE:
        raise HTTPException(status_code=400, detail="That listing is no longer available")

    now = datetime.utcnow()

    interest = db.scalar(
        select(Interest).where(Interest.listing_id == listing.id, Interest.interested_user_id == current_user.id)
    )

    if interest is None:
        interest = Interest(
            listing_id=listing.id,
            interested_user_id=current_user.id,
            message=f"About your offer for my need: {offer.need.title}"[:500],
            status=InterestStatus.ACCEPTED,
            last_activity_at=now,
        )
        db.add(interest)
    else:
        # An enquiry from this person already exists (perhaps closed or declined): it becomes the chat.
        interest.status = InterestStatus.ACCEPTED
        interest.last_activity_at = now
        interest.reminder_sent_at = None
        interest.deal_closed_at = None
        interest.returned_at = None
        interest.received_confirmed = None
        interest.decline_reply = None

    db.flush()

    offer.status = "ACCEPTED"
    offer.interest_id = interest.id
    offer.decided_at = now

    notify(
        db,
        offer.offerer_id,
        "offer_accepted",
        f"{short(current_user.name)} accepted your offer. You can chat now.",
        interest.id,
        actor_id=current_user.id,
        listing_title=listing.title,
    )
    db.commit()

    background_tasks.add_task(
        email_service.send_offer_accepted,
        offerer_name=offer.offerer.name,
        offerer_email=offer.offerer.email,
        owner_name=current_user.name,
        listing_title=listing.title,
        interest_id=interest.id,
    )

    return _present(_load(db, offer.id))


@router.patch("/offers/{offer_id}/decline", response_model=OfferResponse)
def decline_offer(
    offer_id: PathId,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    action_limiter.enforce(user_key(current_user.id, "offer-answer"), "Too many requests. Please try again later.")
    offer = _own_pending(db, offer_id, current_user)

    offer.status = "DECLINED"
    offer.decided_at = datetime.utcnow()

    notify(
        db,
        offer.offerer_id,
        "offer_declined",
        f"{short(current_user.name)} declined your offer.",
        actor_id=current_user.id,
        listing_title=offer.listing.title,
    )
    db.commit()

    return _present(_load(db, offer.id))
