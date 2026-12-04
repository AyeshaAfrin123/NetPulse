"""Public login and authenticated profile routes."""

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.auth import CurrentUser, unauthorized
from app.db.database import SessionDependency
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import create_access_token, verify_dummy_password, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: SessionDependency, response: Response) -> TokenResponse:
    user = session.scalar(select(UserRow).where(UserRow.username == payload.username))
    password = payload.password.get_secret_value()
    if user is None:
        verify_dummy_password(password)
        raise unauthorized()
    valid = verify_password(password, user.hashed_password)
    if not valid or not user.is_active:
        raise unauthorized()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=create_access_token(user))


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser, response: Response) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)
