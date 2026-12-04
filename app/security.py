"""Password hashing and signed access tokens."""

from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from app.config import JWT_ALGORITHM, JWT_EXPIRATION_MINUTES, JWT_SECRET_KEY
from app.db.models import UserRow

password_hasher = PasswordHash.recommended()
_dummy_hash = password_hasher.hash("netpulse-dummy-verification")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return password_hasher.verify(password, hashed_password)
    except (HashVerificationError, UnknownHashError):
        password_hasher.verify(password, _dummy_hash)
        return False


def verify_dummy_password(password: str) -> None:
    password_hasher.verify(password, _dummy_hash)


def create_access_token(user: UserRow) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user.id), "created_at": user.created_at.isoformat(), "iat": now,
         "exp": now + timedelta(minutes=JWT_EXPIRATION_MINUTES)},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> tuple[int, str]:
    payload = jwt.decode(
        token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "iat", "exp", "created_at"]},
    )
    subject = payload["sub"]
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdigit():
        raise jwt.InvalidTokenError("Invalid subject")
    if len(subject) > 19 or subject.startswith("0") or int(subject) > 2**63 - 1:
        raise jwt.InvalidTokenError("Invalid subject")
    created_at = payload["created_at"]
    if not isinstance(created_at, str):
        raise jwt.InvalidTokenError("Invalid user creation time")
    return int(subject), created_at
