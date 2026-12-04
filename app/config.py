"""Local configuration for token signing and browser origins."""

import os
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_MINUTES = 30


def local_signing_secret(path: Path) -> str:
    if not path.exists():
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent,
                prefix=".netpulse-jwt-", delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(secrets.token_urlsafe(48))
                temporary.flush()
                os.fsync(temporary.fileno())
            try:
                os.link(temporary_path, path)
            except FileExistsError:
                pass
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
    return path.read_text(encoding="utf-8").strip()


def load_config() -> tuple[str, list[str]]:
    file_values = dotenv_values(ROOT / ".env")
    secret = os.environ.get("JWT_SECRET_KEY", file_values.get("JWT_SECRET_KEY"))
    if secret is None:
        secret = local_signing_secret(ROOT / ".jwt-secret")
    if len(secret) < 32:
        raise ValueError("JWT_SECRET_KEY must contain at least 32 characters")
    origins_value = os.environ.get(
        "CORS_ORIGINS",
        file_values.get("CORS_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = [origin.strip() for origin in origins_value.split(",") if origin.strip()]
    if not origins:
        raise ValueError("CORS_ORIGINS must contain at least one origin")
    for origin in origins:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.path
            or parsed.query or parsed.fragment or "*" in origin
        ):
            raise ValueError(f"Invalid CORS origin: {origin}")
        try:
            parsed.port
        except ValueError as exc:
            raise ValueError(f"Invalid CORS origin: {origin}") from exc
    return secret, origins


JWT_SECRET_KEY, CORS_ORIGINS = load_config()
