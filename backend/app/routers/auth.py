import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.auth import (
    EmailCodeRequest,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    ResetPasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.user import UserResponse
from app.services import email_codes, email_service
from app.services.auth import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.services.google import (
    GoogleNotConfigured,
    GoogleTokenError,
    GoogleUnavailable,
    verify_google_id_token,
)
from app.utils.names import clean_name
from app.services.rate_limit import (
    account_key,
    account_login_limiter,
    action_limiter,
    client_key,
    code_limiter,
    reset_account_limiter,
    user_key,
    login_limiter,
    register_limiter,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)

security_logger = logging.getLogger("security")


def _require_allowed_domain(email: str) -> None:
    allowed_domains = (
        settings.allowed_email_domain_list
        or ["gmail.com"]
    )

    if any(
        email.endswith(f"@{domain}")
        for domain in allowed_domains
    ):
        return

    if allowed_domains == ["gmail.com"]:
        detail = "Only Gmail addresses are allowed"
    else:
        detail = (
            "Only email addresses from these "
            "domains are allowed: "
            + ", ".join(
                f"@{domain}"
                for domain in allowed_domains
            )
        )

    raise HTTPException(
        status_code=400,
        detail=detail,
    )


def _google_display_name(claims: dict, email: str) -> str:
    # Google does not enforce our name rules, so make the name safe to show instead of refusing the sign-in.
    name = clean_name(str(claims.get("name") or ""))
    if len(name) >= 2:
        return name
    local_part = clean_name(email.split("@", 1)[0])
    return local_part if len(local_part) >= 2 else "Google user"


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):

    register_limiter.enforce(
        client_key(request, "register"),
        "Too many registration attempts. Please try again later.",
    )

    email = data.email.lower()

    _require_allowed_domain(email)

    existing_email = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_email:
        raise HTTPException(
            status_code=409,
            detail="Email already registered",
        )

    existing_phone = data.phone and db.scalar(
        select(User).where(User.phone == data.phone)
    )

    if existing_phone:
        raise HTTPException(
            status_code=409,
            detail="Phone number already registered",
        )

    user = User(
        name=data.name.strip(),
        email=email,
        phone=data.phone,
        password_hash=hash_password(data.password),
        role=data.role,
        joining_date=data.joining_date,
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        # A simultaneous registration won the race past the checks above.
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email or phone number already registered",
        )

    db.refresh(user)

    background_tasks.add_task(
        email_service.send_welcome,
        name=user.name,
        email=user.email,
    )

    return user


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):

    client_ip = request.client.host if request.client else "unknown"

    login_limiter.enforce(
        client_key(request, "login"),
        "Too many login attempts. Please try again later.",
    )

    # Per-account limit blunts distributed brute force from rotating IPs
    account_login_limiter.enforce(
        account_key(data.email),
        "Too many login attempts for this account. Please try again later.",
    )

    user = db.scalar(
        select(User).where(
            User.email == data.email.lower()
        )
    )

    # Google-only accounts have no password hash and can never match here.
    if (
        not user
        or not user.password_hash
        or not verify_password(
            data.password,
            user.password_hash,
        )
    ):
        security_logger.warning("login_failed ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Only after the password matched, so this never tells a stranger that the account exists.
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    token = create_access_token(user.id)

    # "bearer" is the OAuth token type literal, not a secret (B105 is a known
    # bandit false positive for this key name; suppressed inline below).
    return {
        "access_token": token,
        "token_type": "bearer",  # nosec B105
    }


@router.post(
    "/google",
    response_model=TokenResponse,
)
def google_login(
    data: GoogleLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Sign in, or sign up on first use, with a Google ID token."""

    client_ip = request.client.host if request.client else "unknown"

    login_limiter.enforce(
        client_key(request, "google"),
        "Too many login attempts. Please try again later.",
    )

    try:
        claims = verify_google_id_token(data.credential)
    except (GoogleNotConfigured, GoogleUnavailable):
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is not available right now. Please use your email and password.",
        )
    except GoogleTokenError:
        security_logger.warning("google_login_failed ip=%s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google sign-in failed. Please try again.",
        )

    email = claims["email"].strip().lower()
    google_sub = str(claims["sub"])

    user = db.scalar(select(User).where(User.google_sub == google_sub))

    if user is None:
        _require_allowed_domain(email)

        # An existing account is never merged automatically: registration does
        # not prove mailbox ownership, so merging would let whoever registered
        # an address first keep access after its real owner signs in with Google.
        if db.scalar(select(User).where(User.email == email)):
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Please log in with your password.",
            )

        user = User(
            name=_google_display_name(claims, email),
            email=email,
            google_sub=google_sub,
            # Google only signs in addresses it has verified (checked in verify_google_id_token).
            email_verified_at=datetime.utcnow(),
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            # Two first-time requests raced; the other one created the account.
            db.rollback()
            user = db.scalar(select(User).where(User.google_sub == google_sub))
            if user is None:
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists. Please log in with your password.",
                )
        else:
            db.refresh(user)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",  # nosec B105
    }


@router.get(
    "/me",
    response_model=UserResponse,
)
def me(
    current_user: User = Depends(get_current_user),
):
    return current_user

CODE_REJECTED = "code: That code is wrong or has expired"


@router.post("/resend-verification")
def send_verification_code(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Email a 6-digit code to confirm the logged-in member's address."""

    if current_user.email_verified:
        return {"sent": False, "verified": True}

    action_limiter.enforce(
        user_key(current_user.id, "verify-email"),
        "Too many attempts. Please try again later.",
    )

    code = email_codes.issue(db, current_user, email_codes.VERIFY_EMAIL)

    if code is None:
        raise HTTPException(
            status_code=429,
            detail="A code was sent less than a minute ago. Check your inbox, then try again.",
        )

    db.commit()

    background_tasks.add_task(
        email_service.send_code,
        name=current_user.name,
        email=current_user.email,
        code=code,
    )

    return {"sent": True, "verified": False}


@router.post(
    "/verify-email",
    response_model=UserResponse,
)
def verify_email(
    data: EmailCodeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):

    action_limiter.enforce(
        user_key(current_user.id, "verify-email"),
        "Too many attempts. Please try again later.",
    )

    if not current_user.email_verified:
        if not email_codes.redeem(db, current_user, email_codes.VERIFY_EMAIL, data.code):
            raise HTTPException(status_code=422, detail=CODE_REJECTED)

        current_user.email_verified_at = datetime.utcnow()
        db.commit()
        db.refresh(current_user)

    return current_user


@router.post("/forgot-password")
def forgot_password(
    data: ForgotPasswordRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Email a reset code. The answer is the same whether or not the address has an account."""

    code_limiter.enforce(
        client_key(request, "forgot-password"),
        "Too many attempts. Please try again later.",
    )

    email = data.email.lower()

    reset_account_limiter.enforce(
        account_key(email),
        "Too many attempts. Please try again later.",
    )

    user = db.scalar(select(User).where(User.email == email))

    if user is not None and user.is_active:
        if not user.password_hash:
            background_tasks.add_task(
                email_service.send_google_only_notice,
                name=user.name,
                email=user.email,
            )
        else:
            code = email_codes.issue(db, user, email_codes.RESET_PASSWORD)

            if code is not None:
                db.commit()
                background_tasks.add_task(
                    email_service.send_code,
                    name=user.name,
                    email=user.email,
                    code=code,
                    reset=True,
                )

    return {"message": "If that address has an account, a code is on its way."}


@router.post("/reset-password")
def reset_password(
    data: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):

    code_limiter.enforce(
        client_key(request, "reset-password"),
        "Too many attempts. Please try again later.",
    )

    client_ip = request.client.host if request.client else "unknown"

    user = db.scalar(select(User).where(User.email == data.email.lower()))

    if (
        user is None
        or not user.is_active
        or not email_codes.redeem(db, user, email_codes.RESET_PASSWORD, data.code)
    ):
        security_logger.warning("password_reset_failed ip=%s", client_ip)
        raise HTTPException(status_code=422, detail=CODE_REJECTED)

    now = datetime.utcnow()

    user.password_hash = hash_password(data.new_password)
    # Every token issued before now stops working, so a stolen session is signed out.
    user.pwd_changed_at = now

    # The code reached their inbox, which is exactly what confirming an address proves.
    if user.email_verified_at is None:
        user.email_verified_at = now

    db.commit()

    security_logger.info("password_reset user_id=%s ip=%s", user.id, client_ip)

    return {"message": "Password changed. Log in with your new password."}
