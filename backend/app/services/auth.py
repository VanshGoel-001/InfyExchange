from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import settings


# Pin Argon2id explicitly instead of relying on the library default, so a
# pwdlib upgrade cannot silently change the hashing algorithm.
password_hash = PasswordHash((Argon2Hasher(),))


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    return password_hash.verify(
        plain_password,
        hashed_password,
    )


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )

    payload = {
        "sub": str(user_id),
        "exp": expire,
        # Lets a password change sign out every token issued before it.
        "iat": datetime.now(timezone.utc),
    }

    return jwt.encode(
        payload,
        settings.secret_key,
        algorithm=settings.algorithm,
    )


def decode_token(token: str) -> tuple[int, int | None]:
    """The user id and when the token was issued (seconds since 1970; None for tokens from before `iat` existed)."""
    payload = jwt.decode(
        token,
        settings.secret_key,
        algorithms=[settings.algorithm],
    )

    user_id = payload.get("sub")

    if not user_id:
        raise ValueError("Invalid token")

    issued_at = payload.get("iat")

    return int(user_id), int(issued_at) if issued_at is not None else None


def decode_access_token(token: str) -> int:
    return decode_token(token)[0]