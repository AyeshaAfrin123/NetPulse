"""Authentication and authorization dependencies."""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db.database import SessionDependency
from app.db.models import UserRow
from app.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    session: SessionDependency,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UserRow:
    if credentials is None:
        raise unauthorized()
    try:
        user_id, created_at = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, TypeError, ValueError):
        raise unauthorized() from None
    user = session.get(UserRow, user_id)
    if user is None or not user.is_active or user.created_at.isoformat() != created_at:
        raise unauthorized()
    return user


CurrentUser = Annotated[UserRow, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> UserRow:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return user
