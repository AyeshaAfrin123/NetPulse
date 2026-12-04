import secrets
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import UserRow
from app.security import hash_password, verify_password
from scripts import seed_users


@pytest.fixture(scope="module")
def password_and_hash() -> tuple[str, str]:
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


def test_seed_is_idempotent_and_preserves_existing_users(
    db_session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch,
    password_and_hash: tuple[str, str],
) -> None:
    monkeypatch.setattr(seed_users, "SessionLocal", db_session_factory)
    password = password_and_hash[0]
    with db_session_factory.begin() as session:
        session.add(UserRow(username="existing-learner", role="viewer",
                            hashed_password=password_and_hash[1]))
    passwords = {"DEMO_ADMIN_PASSWORD": password, "DEMO_VIEWER_PASSWORD": password}
    assert seed_users.seed_users(passwords) == (2, 0)
    assert seed_users.seed_users(passwords) == (0, 2)
    with db_session_factory() as session:
        users = {user.username: user for user in session.scalars(select(UserRow))}
        assert set(users) == {"existing-learner", "demo_admin", "demo_viewer"}
        assert users["existing-learner"].hashed_password == password_and_hash[1]
        assert users["demo_admin"].role == "admin"
        assert users["demo_viewer"].role == "viewer"
        assert all(users[name].is_active for name in ("demo_admin", "demo_viewer"))
        assert all(verify_password(password, users[name].hashed_password)
                   for name in ("demo_admin", "demo_viewer"))
        admin_hash = users["demo_admin"].hashed_password
    changed_passwords = {key: "different-test-value" for key in passwords}
    assert seed_users.seed_users(changed_passwords) == (0, 2)
    with db_session_factory() as session:
        assert session.scalar(select(UserRow).where(UserRow.username == "demo_admin")).hashed_password == admin_hash


def test_conflicting_account_rolls_back_seed(
    db_session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch,
    password_and_hash: tuple[str, str],
) -> None:
    monkeypatch.setattr(seed_users, "SessionLocal", db_session_factory)
    with db_session_factory.begin() as session:
        session.add(UserRow(username="demo_viewer", role="admin",
                            hashed_password=password_and_hash[1]))
    passwords = {key: password_and_hash[0] for _, _, key in seed_users.DEMO_USERS}
    with pytest.raises(ValueError, match="different role or is inactive"):
        seed_users.seed_users(passwords)
    with db_session_factory() as session:
        assert list(session.scalars(select(UserRow.username))) == ["demo_viewer"]


def test_password_configuration_requires_both_valid_values(tmp_path: Path) -> None:
    path = tmp_path / "demo.env"
    path.write_text("DEMO_ADMIN_PASSWORD=short\n", encoding="utf-8")
    with pytest.raises(ValueError, match="DEMO_ADMIN_PASSWORD"):
        seed_users.load_passwords(path)
    path.write_text("DEMO_ADMIN_PASSWORD=a-valid-test-password\n", encoding="utf-8")
    with pytest.raises(ValueError, match="DEMO_VIEWER_PASSWORD"):
        seed_users.load_passwords(path)
    path.write_text("DEMO_ADMIN_PASSWORD=a-valid-test-password\n"
                    "DEMO_VIEWER_PASSWORD=another-valid-test-password\n", encoding="utf-8")
    assert set(seed_users.load_passwords(path)) == {"DEMO_ADMIN_PASSWORD", "DEMO_VIEWER_PASSWORD"}
