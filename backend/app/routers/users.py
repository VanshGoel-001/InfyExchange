import asyncio
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, Response

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.interest import Interest
from app.models.listing import Listing
from app.models.need import Need
from app.models.user import User
from app.models.phone_history import PhoneHistory
from app.schemas.auth import DeleteAccount, PasswordChange, TokenResponse
from app.schemas.user import (
    CompleteProfileRequest,
    PhoneResponse,
    PhoneUpdate,
    ProfileUpdate,
    UserActivitySummary,
    UserResponse,
)
from app.services import account_data, email_codes, email_service
from app.services.auth import create_access_token, hash_password, verify_password
from app.services.cloudinary import delete_image, upload_avatar
from app.services.phone import TAKEN, require_phone
from app.services.rate_limit import action_limiter, user_key
from app.utils.enums import InterestStatus


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/users",
    tags=["Users"],
)


@router.get(
    "/me",
    response_model=UserResponse,
)
def get_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user


@router.post(
    "/me/complete-profile",
    response_model=UserResponse,
)
def complete_profile(
    data: CompleteProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Role and joining date for an account that has none yet (kept for older clients; PATCH /me does the same)."""

    if current_user.profile_complete:
        raise HTTPException(
            status_code=409,
            detail="Your profile is already complete",
        )

    if data.phone and not current_user.phone:
        require_phone(db, current_user, data.phone)

    current_user.role = data.role
    current_user.joining_date = data.joining_date

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Phone number already registered",
        )

    db.refresh(current_user)
    return current_user


@router.patch(
    "/me",
    response_model=UserResponse,
)
def update_profile(
    data: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if data.role is not None:
        current_user.role = data.role
    if data.joining_date is not None:
        current_user.joining_date = data.joining_date
    if data.digest_opt_in is not None:
        current_user.digest_opt_in = data.digest_opt_in

    db.commit()
    db.refresh(current_user)
    return current_user


@router.patch(
    "/me/phone",
    response_model=PhoneResponse,
)
def update_phone(
    data: PhoneUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save the first number for free, or change it. A member may change their number twice."""

    action_limiter.enforce(
        user_key(current_user.id, "phone-edit"),
        "Too many attempts. Please try again later.",
    )

    if not current_user.phone:
        require_phone(db, current_user, data.phone)
        db.commit()
        return {"phone": current_user.phone, "edits_left": current_user.phone_edits_left}

    if data.phone == current_user.phone:
        return {"phone": current_user.phone, "edits_left": current_user.phone_edits_left}

    if db.scalar(select(User.id).where(User.phone == data.phone, User.id != current_user.id)) is not None:
        raise HTTPException(status_code=409, detail=TAKEN)

    old_phone = current_user.phone

    try:
        # One statement, so two simultaneous edits can never get past the limit.
        changed = db.execute(
            update(User)
            .where(User.id == current_user.id, User.phone_edit_count < User.PHONE_EDITS_ALLOWED)
            .values(
                phone=data.phone,
                phone_edit_count=User.phone_edit_count + 1,
                phone_updated_at=datetime.utcnow(),
            )
        ).rowcount
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=TAKEN)

    if not changed:
        db.rollback()
        raise HTTPException(
            status_code=403,
            detail="You have no phone number changes left.",
        )

    db.add(PhoneHistory(user_id=current_user.id, old_phone=old_phone, new_phone=data.phone))
    db.commit()
    db.refresh(current_user)

    return {"phone": current_user.phone, "edits_left": current_user.phone_edits_left}


@router.get(
    "/me/summary",
    response_model=UserActivitySummary,
)
def get_activity_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    my_listings_count = db.scalar(
        select(func.count(Listing.id))
        .where(Listing.owner_id == current_user.id)
    )

    my_needs_count = db.scalar(
        select(func.count(Need.id))
        .where(Need.user_id == current_user.id)
    )

    my_interests_count = db.scalar(
        select(func.count(Interest.id))
        .where(Interest.interested_user_id == current_user.id)
    )

    requests_received_count = db.scalar(
        select(func.count(Interest.id))
        .join(Listing)
        .where(Listing.owner_id == current_user.id)
    )

    pending_requests_received_count = db.scalar(
        select(func.count(Interest.id))
        .join(Listing)
        .where(
            Listing.owner_id == current_user.id,
            Interest.status == InterestStatus.PENDING
        )
    )

    return {
        "my_listings_count": my_listings_count or 0,
        "my_needs_count": my_needs_count or 0,
        "my_interests_count": my_interests_count or 0,
        "requests_received_count": requests_received_count or 0,
        "pending_requests_received_count": pending_requests_received_count or 0,
    }

@router.post(
    "/me/password",
    response_model=TokenResponse,
)
def set_password(
    data: PasswordChange,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the password, or add a first one to an account that signs in with Google.

    Every other session is signed out; the token in the answer keeps this one going.
    """

    action_limiter.enforce(
        user_key(current_user.id, "password"),
        "Too many attempts. Please try again later.",
    )

    if current_user.password_hash and not (
        data.current_password
        and verify_password(data.current_password, current_user.password_hash)
    ):
        raise HTTPException(
            status_code=422,
            detail="current_password: That is not your current password",
        )

    current_user.password_hash = hash_password(data.new_password)
    current_user.pwd_changed_at = datetime.utcnow()
    db.commit()

    return {
        "access_token": create_access_token(current_user.id),
        "token_type": "bearer",  # nosec B105
    }


async def _delete_avatar_file(public_id: str | None) -> None:
    if not public_id:
        return
    try:
        await asyncio.to_thread(delete_image, public_id)
    except Exception:
        # The profile change still goes through; the orphaned image is logged for clean-up.
        logger.exception("Could not delete avatar %s", public_id)


@router.post(
    "/me/avatar",
    response_model=UserResponse,
)
async def upload_my_avatar(
    image: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Set or replace the profile photo. Same type, size and content checks as listing photos."""

    action_limiter.enforce(
        user_key(current_user.id, "avatar"),
        "Too many attempts. Please try again later.",
    )

    try:
        result = await upload_avatar(image, current_user.id)
    except ValueError as exc:
        # ValueError messages come from our own checks (type, size) and are user-safe.
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Avatar upload failed for user %s", current_user.id)
        raise HTTPException(status_code=400, detail="Failed to upload the photo. Please try again.")

    old_public_id = current_user.avatar_public_id

    current_user.avatar_url = result["url"]
    current_user.avatar_public_id = result["public_id"]
    db.commit()
    db.refresh(current_user)

    await _delete_avatar_file(old_public_id)

    return current_user


@router.delete(
    "/me/avatar",
    response_model=UserResponse,
)
async def delete_my_avatar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    action_limiter.enforce(
        user_key(current_user.id, "avatar"),
        "Too many attempts. Please try again later.",
    )

    old_public_id = current_user.avatar_public_id

    current_user.avatar_url = None
    current_user.avatar_public_id = None
    db.commit()
    db.refresh(current_user)

    await _delete_avatar_file(old_public_id)

    return current_user


@router.get("/me/export")
def export_my_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A copy of the member's own data as a JSON file. Never another member's contact details or words."""

    action_limiter.enforce(
        user_key(current_user.id, "export"),
        "Too many attempts. Please try again later.",
    )

    import json

    body = json.dumps(account_data.export_member(db, current_user), indent=2, ensure_ascii=False)

    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="infyexchange-my-data.json"', "Cache-Control": "no-store"},
    )


@router.post("/me/delete-code")
def send_delete_code(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Email a 6-digit code to confirm deleting an account that has no password (it signs in with Google)."""

    action_limiter.enforce(
        user_key(current_user.id, "delete-code"),
        "Too many attempts. Please try again later.",
    )

    if current_user.password_hash:
        raise HTTPException(status_code=400, detail="Confirm with your password instead.")

    code = email_codes.issue(db, current_user, email_codes.DELETE_ACCOUNT)

    if code is None:
        raise HTTPException(
            status_code=429,
            detail="A code was sent less than a minute ago. Check your inbox, then try again.",
        )

    db.commit()
    background_tasks.add_task(
        email_service.send_code, name=current_user.name, email=current_user.email, code=code, delete=True
    )

    return {"sent": True}


@router.delete("/me")
def delete_my_account(
    data: DeleteAccount,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete the account and everything of the member's. It cannot be undone."""

    action_limiter.enforce(
        user_key(current_user.id, "delete-account"),
        "Too many attempts. Please try again later.",
    )

    if current_user.password_hash:
        if not (data.password and verify_password(data.password, current_user.password_hash)):
            raise HTTPException(status_code=422, detail="password: That is not your password")
    elif not (data.code and email_codes.redeem(db, current_user, email_codes.DELETE_ACCOUNT, data.code)):
        raise HTTPException(status_code=422, detail="code: That code is wrong or has expired")

    if account_data.last_admin(db, current_user):
        raise HTTPException(
            status_code=409,
            detail="You are the only admin. Make someone else an admin before deleting this account.",
        )

    account_data.delete_member(db, current_user)

    return {"message": "Your account was deleted."}
