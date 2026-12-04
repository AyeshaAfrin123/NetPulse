"""Create two local demonstration accounts without changing existing users."""

from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import select

from app.config import ROOT
from app.db.database import SessionLocal, engine
from app.db.models import UserRow
from app.security import hash_password

DEMO_USERS = (
    ("demo_admin", "admin", "DEMO_ADMIN_PASSWORD"),
    ("demo_viewer", "viewer", "DEMO_VIEWER_PASSWORD"),
)


def load_passwords(path: Path) -> dict[str, str]:
    values = dotenv_values(path)
    passwords = {}
    for _, _, key in DEMO_USERS:
        value = values.get(key)
        if value is None or not 12 <= len(value) <= 1024:
            raise ValueError(f"{key} must be set in the local .env and be 12-1024 characters")
        passwords[key] = value
    return passwords


def seed_users(passwords: dict[str, str]) -> tuple[int, int]:
    created = 0
    with SessionLocal.begin() as session:
        for username, role, key in DEMO_USERS:
            user = session.scalar(select(UserRow).where(UserRow.username == username))
            if user is not None:
                if user.role != role or not user.is_active:
                    raise ValueError(f"Existing {username} has a different role or is inactive; no users changed")
                continue
            session.add(UserRow(
                username=username,
                hashed_password=hash_password(passwords[key]),
                role=role,
                is_active=True,
            ))
            created += 1
    return created, len(DEMO_USERS) - created


def main() -> None:
    try:
        passwords = load_passwords(ROOT / ".env")
        if engine.url.database is None or not Path(engine.url.database).is_file():
            raise ValueError("Configured SQLite database does not exist; start the application first")
        created, existing = seed_users(passwords)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Demo users created: {created}; existing and unchanged: {existing}")
    print("Demo usernames: demo_admin (admin), demo_viewer (viewer)")


if __name__ == "__main__":
    main()
