from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, inspect, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse


def test_user_uniqueness_role_and_utc_round_trip(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(UserRow(
            username="viewer1", hashed_password="example-hash", role="viewer",
            created_at=datetime(2026, 1, 1, 9, tzinfo=timezone(timedelta(hours=3))),
        ))
        session.commit()
        user = session.scalar(select(UserRow).where(UserRow.username == "viewer1"))
        assert user is not None
        assert user.is_active is True
        assert user.created_at == datetime(2026, 1, 1, 6, tzinfo=timezone.utc)
        assert user.created_at.tzinfo == timezone.utc
        assert any(index["unique"] and index["column_names"] == ["username"]
                   for index in inspect(engine).get_indexes("users"))

        session.add(UserRow(username="viewer1", hashed_password="other-hash", role="admin"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        session.add(UserRow(username="viewer2", hashed_password="example-hash", role="owner"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_user_created_at_defaults_to_aware_utc_and_rejects_naive(engine: Engine) -> None:
    with Session(engine) as session:
        user = UserRow(username="admin1", hashed_password="example-hash", role="admin")
        session.add(user)
        session.commit()
        assert user.created_at.utcoffset() == timedelta(0)
        session.add(UserRow(
            username="admin2", hashed_password="example-hash", role="admin",
            created_at=datetime(2026, 1, 1),
        ))
        with pytest.raises(StatementError, match="created_at must include a timezone"):
            session.commit()
        session.rollback()


def test_public_schemas_do_not_expose_password_hashes(engine: Engine) -> None:
    login = LoginRequest(username="viewer1", password="not-a-real-password")
    assert "not-a-real-password" not in repr(login)
    with pytest.raises(ValidationError):
        LoginRequest(username="viewer1", password="")

    with Session(engine) as session:
        user = UserRow(username="viewer1", hashed_password="example-hash", role="viewer")
        session.add(user)
        session.commit()
        response = UserResponse.model_validate(user)
        assert set(response.model_dump()) == {
            "id", "username", "role", "is_active", "created_at"
        }
        assert "example-hash" not in response.model_dump_json()
        assert "hashed_password" not in UserResponse.model_json_schema()["properties"]

    token = TokenResponse(access_token="example-token")
    assert token.model_dump() == {"access_token": "example-token", "token_type": "bearer"}
    assert "example-token" not in repr(token)
