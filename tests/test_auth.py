import logging
import secrets
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app import config
from app.config import JWT_ALGORITHM, JWT_SECRET_KEY
from app.db.models import DeviceRow, UserRow
from app.main import app
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.security import hash_password, verify_password


@pytest.fixture(scope="session")
def password_and_hash() -> tuple[str, str]:
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def auth_client(
    db_session_factory: sessionmaker[Session], password_and_hash: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str],
) -> Iterator[TestClient]:
    monkeypatch.setattr(logging.getLogger("app"), "handlers", [])
    with db_session_factory.begin() as session:
        session.add_all(
            [
                UserRow(username="admin-test", hashed_password=password_and_hash[1], role="admin"),
                UserRow(username="viewer-test", hashed_password=password_and_hash[1], role="viewer"),
                UserRow(username="inactive-test", hashed_password=password_and_hash[1],
                        role="viewer", is_active=False),
                UserRow(username="malformed-test", hashed_password="invalid-hash", role="viewer"),
                DeviceRow(device_id="TEST-1", name="Test", device_type="router",
                          ip_address="192.168.10.1", status="online"),
            ]
        )
    client = TestClient(app, raise_server_exceptions=False)
    yield client
    client.close()


def login(client: TestClient, username: str, password: str) -> str:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["token_type"] == "bearer"
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_public_routes_login_and_safe_profile(
    auth_client: TestClient, password_and_hash: tuple[str, str]
) -> None:
    assert auth_client.get("/health").json() == {"status": "ok"}
    assert auth_client.get("/docs").status_code == 200
    assert auth_client.get("/openapi.json").status_code == 200
    token = login(auth_client, "admin-test", password_and_hash[0])
    response = auth_client.get("/auth/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert set(response.json()) == {"id", "username", "role", "is_active", "created_at"}
    assert response.json()["role"] == "admin"
    assert password_and_hash[1] not in response.text


def test_invalid_login_is_generic_and_dummy_verification_is_used(
    auth_client: TestClient, password_and_hash: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.routes import auth

    calls: list[str] = []
    original = auth.verify_dummy_password

    def verify_dummy(password: str) -> None:
        calls.append(password)
        original(password)

    monkeypatch.setattr(auth, "verify_dummy_password", verify_dummy)
    cases = [
        ("unknown-test", password_and_hash[0]),
        ("admin-test", "wrong-password"),
        ("inactive-test", password_and_hash[0]),
        ("malformed-test", password_and_hash[0]),
    ]
    for username, password in cases:
        response = auth_client.post(
            "/auth/login", json={"username": username, "password": password}
        )
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid authentication credentials"}
        assert response.headers["www-authenticate"] == "Bearer"
    assert calls == [password_and_hash[0]]
    assert not verify_password(password_and_hash[0], "$argon2id$v=19$malformed")


def test_token_failures_and_claim_validation(
    auth_client: TestClient, password_and_hash: tuple[str, str]
) -> None:
    token = login(auth_client, "admin-test", password_and_hash[0])
    payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    assert payload["exp"] - payload["iat"] == 30 * 60
    segments = token.split(".")
    segments[2] = ("A" if segments[2][0] != "A" else "B") + segments[2][1:]
    expired = dict(payload, exp=datetime.now(timezone.utc) - timedelta(seconds=1))
    missing = {key: value for key, value in payload.items() if key != "iat"}
    bad_subject = dict(payload, sub="99999999999999999999")
    missing_creation = {key: value for key, value in payload.items() if key != "created_at"}
    wrong_creation = dict(payload, created_at="not-the-user-creation-time")
    invalid_tokens = [
        "malformed", ".".join(segments),
        jwt.encode(expired, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM),
        jwt.encode(missing, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM),
        jwt.encode(bad_subject, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM),
        jwt.encode(missing_creation, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM),
        jwt.encode(wrong_creation, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM),
        jwt.encode(payload, "wrong-test-signing-key-that-is-long-enough", algorithm="HS256"),
        jwt.encode(payload, key="", algorithm="none"),
    ]
    for headers in [{}, {"Authorization": "Basic not-a-token"}] + [
        bearer(value) for value in invalid_tokens
    ]:
        response = auth_client.get("/auth/me", headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_revocation_role_changes_and_recreated_user(
    auth_client: TestClient, db_session_factory: sessionmaker[Session],
    password_and_hash: tuple[str, str],
) -> None:
    token = login(auth_client, "admin-test", password_and_hash[0])
    headers = bearer(token)
    with db_session_factory.begin() as session:
        user = session.query(UserRow).filter_by(username="admin-test").one()
        user.role = "viewer"
    assert auth_client.get("/auth/me", headers=headers).json()["role"] == "viewer"
    assert auth_client.patch("/devices/TEST-1/status", headers=headers,
                             json={"status": "offline"}).status_code == 403
    with db_session_factory.begin() as session:
        user = session.query(UserRow).filter_by(username="admin-test").one()
        user.is_active = False
    assert auth_client.get("/auth/me", headers=headers).status_code == 401
    with db_session_factory.begin() as session:
        user = session.query(UserRow).filter_by(username="admin-test").one()
        session.delete(user)
    assert auth_client.get("/auth/me", headers=headers).status_code == 401
    with db_session_factory.begin() as session:
        session.add(UserRow(id=1, username="replacement-test", role="admin",
                            hashed_password=password_and_hash[1]))
    assert auth_client.get("/auth/me", headers=headers).status_code == 401


def test_admin_viewer_and_anonymous_route_matrix(
    auth_client: TestClient, password_and_hash: tuple[str, str]
) -> None:
    admin = bearer(login(auth_client, "admin-test", password_and_hash[0]))
    viewer = bearer(login(auth_client, "viewer-test", password_and_hash[0]))
    reads = ["/devices", "/devices/summary", "/devices/TEST-1",
             "/devices/TEST-1/probe", "/alerts", "/analytics/devices"]
    for path in reads:
        assert auth_client.get(path).status_code == 401
        assert auth_client.get(path, headers=viewer).status_code == 200
        assert auth_client.get(path, headers=admin).status_code == 200
    device = {"device_id": "TEST-2", "name": "Second", "device_type": "switch",
              "ip_address": "192.168.10.2"}
    for method, path, payload in [
        ("post", "/devices", device),
        ("patch", "/devices/TEST-1/status", {"status": "offline"}),
    ]:
        request = getattr(auth_client, method)
        assert request(path, json=payload).status_code == 401
        assert request(path, headers=viewer, json=payload).status_code == 403
        assert request(path, headers=admin, json=payload).status_code in (200, 201)
    assert auth_client.post("/devices", headers=admin,
                            json=dict(device, device_id="TEST-3", ip_address="invalid")).status_code == 422


def test_login_input_and_logs_do_not_expose_secrets(
    auth_client: TestClient, password_and_hash: tuple[str, str],
    capfd: pytest.CaptureFixture[str],
) -> None:
    secret = password_and_hash[0]
    with auth_client:
        invalid = auth_client.post("/auth/login", json={"username": "", "password": secret})
        assert invalid.status_code == 422
        assert secret not in invalid.text
        token = login(auth_client, "admin-test", secret)
        auth_client.get("/auth/me", headers=bearer(token))
        structlog.get_logger("app.redaction_test").info(
            "redaction", password=secret, hashed_password=password_and_hash[1], access_token=token
        )
    logs = capfd.readouterr().err
    assert "--- Logging error ---" not in logs, logs.split("Message:")[0]
    assert secret not in logs
    assert password_and_hash[1] not in logs
    assert token not in logs
    assert '"password": "***"' in logs


def test_cors_preflights_security_headers_and_request_ids(
    auth_client: TestClient, password_and_hash: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin = "http://localhost:5173"
    headers = {"Origin": origin, "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "authorization,content-type,x-request-id"}
    allowed = auth_client.options("/devices", headers=headers)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == origin
    loopback = auth_client.options(
        "/devices", headers=dict(headers, Origin="http://127.0.0.1:5173")
    )
    assert loopback.status_code == 200
    assert loopback.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    denied = auth_client.options("/devices", headers=dict(headers, Origin="https://evil.example"))
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers
    forbidden_method = auth_client.options(
        "/devices", headers=dict(headers, **{"Access-Control-Request-Method": "DELETE"})
    )
    assert forbidden_method.status_code == 400

    token = login(auth_client, "admin-test", password_and_hash[0])

    def fail(_repository: SQLAlchemyDeviceRepository) -> list:
        raise RuntimeError("sensitive exception details")

    monkeypatch.setattr(SQLAlchemyDeviceRepository, "list_devices", fail)
    responses = [
        allowed, denied,
        auth_client.get("/health", headers={"Origin": origin, "X-Request-ID": "trace-123"}),
        auth_client.get("/devices"),
        auth_client.get("/devices", headers=bearer(token)),
    ]
    assert responses[2].headers["access-control-allow-origin"] == origin
    assert responses[2].headers["x-request-id"] == "trace-123"
    assert responses[-1].status_code == 500
    assert "sensitive exception details" not in responses[-1].text
    for response in responses:
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert response.headers["x-request-id"]


def test_probe_does_not_change_devices_or_alerts(
    auth_client: TestClient, db_session_factory: sessionmaker[Session],
    password_and_hash: tuple[str, str],
) -> None:
    from sqlalchemy import func, select

    from app.db.models import AlertRow

    viewer = bearer(login(auth_client, "viewer-test", password_and_hash[0]))
    with db_session_factory() as session:
        before_status = session.get(DeviceRow, "TEST-1").status
        before_alerts = session.scalar(select(func.count()).select_from(AlertRow))
    assert auth_client.get("/devices/TEST-1/probe", headers=viewer).status_code == 200
    with db_session_factory() as session:
        assert session.get(DeviceRow, "TEST-1").status == before_status
        assert session.scalar(select(func.count()).select_from(AlertRow)) == before_alerts


def test_local_signing_secret_is_stable_and_concurrent(tmp_path: Path) -> None:
    path = tmp_path / "secret"
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: config.local_signing_secret(path), range(16)))
    assert len(set(results)) == 1
    assert len(results[0]) >= 32
    assert config.local_signing_secret(path) == results[0]
    assert path.stat().st_mode & 0o077 == 0
    assert not list(tmp_path.glob(".netpulse-jwt-*"))


def test_configuration_rejects_bad_secret_and_origins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    first, origins = config.load_config()
    assert config.load_config()[0] == first
    assert origins == ["http://localhost:5173", "http://127.0.0.1:5173"]
    monkeypatch.setenv("JWT_SECRET_KEY", "short")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        config.load_config()
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(32))
    for bad in ["*", "https://example.com/path", "http://user@example.com", ""]:
        monkeypatch.setenv("CORS_ORIGINS", bad)
        with pytest.raises(ValueError, match="CORS"):
            config.load_config()
