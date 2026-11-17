import calendar
import logging
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.services.auth import decode_token


security = HTTPBearer()

security_logger = logging.getLogger("security")

LAST_SEEN_EVERY = timedelta(hours=1)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    request: Request = None,
    db: Session = Depends(get_db),
) -> User:

    token = credentials.credentials
    client_ip = request.client.host if request and request.client else "unknown"

    try:
        user_id, issued_at = decode_token(token)
    except Exception:
        security_logger.warning("auth_failed reason=invalid_token ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    user = db.get(User, user_id)

    if not user:
        security_logger.warning("auth_failed reason=user_not_found ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if not user.is_active:
        security_logger.warning("deactivated_account_access user_id=%s ip=%s", user.id, client_ip)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    # A password change signs out every other session: tokens issued before it stop working.
    # Whole seconds on both sides, so the token issued by the change itself is accepted.
    if user.pwd_changed_at is not None and (
        issued_at is None
        or issued_at < calendar.timegm(user.pwd_changed_at.timetuple())
    ):
        security_logger.warning("auth_failed reason=token_before_password_change ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )

    # At most one write an hour per member: enough for "active members" and for choosing who gets the digest.
    now = datetime.utcnow()
    if user.last_seen_at is None or user.last_seen_at < now - LAST_SEEN_EVERY:
        user.last_seen_at = now
        db.commit()

    return user


def require_verified_email(user: User) -> None:
    """Posting and enquiring need a confirmed address (new accounts confirm with an emailed code)."""
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Confirm your email address first.",
        )


def get_current_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_admin:
        security_logger.warning(
            "admin_access_denied user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative privileges required.",
        )
    return current_user