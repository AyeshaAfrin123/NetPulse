import json
import logging
import re
from collections.abc import Iterator
from datetime import datetime
from uuid import UUID

import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.auth import get_current_user
from app.db.database import get_session
from app.db.models import AlertRow, DeviceRow, UserRow
from app.main import app
from app.models import AlertResponse
from app.repositories.contracts import DeviceRecord
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


@pytest.fixture(autouse=True)
def authenticated_route_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        app.dependency_overrides, get_current_user,
        lambda: UserRow(username="test-admin", hashed_password="unused", role="admin"),
    )


@pytest.fixture
def client(
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> Iterator[TestClient]:
    def override_get_session() -> Iterator[Session]:
        session = db_session_factory()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    monkeypatch.setattr(logging.getLogger("app"), "handlers", [])
    app.dependency_overrides[get_session] = override_get_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "supplied_id,expected_id",
    [(None, None), ("lab-trace-101", "lab-trace-101"), ("invalid id", None)],
)
def test_request_ids_and_rendered_logs(
    client: TestClient,
    capfd: pytest.CaptureFixture[str],
    supplied_id: str | None,
    expected_id: str | None,
) -> None:
    headers = {"X-Request-ID": supplied_id} if supplied_id is not None else {}
    with client:
        response = client.get("/devices/unknown-404", headers=headers)

    assert response.status_code == 404
    assert response.json() == {"detail": "Device unknown-404 was not found"}
    request_id = response.headers["X-Request-ID"]
    if expected_id is None:
        assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    else:
        assert request_id == expected_id

    output = capfd.readouterr().err
    assert "--- Logging error ---" not in output, output
    events = [json.loads(line) for line in output.splitlines() if line]
    assert [(event["event"], event["level"]) for event in events] == [
        ("device_request_error", "warning"),
        ("request_completed", "info"),
    ]
    assert all(event["request_id"] == request_id for event in events)
    assert all(datetime.fromisoformat(event["timestamp"]) for event in events)
    if supplied_id and expected_id is None:
        assert supplied_id not in output


def test_client_logs_redact_fake_token(
    client: TestClient, capfd: pytest.CaptureFixture[str]
) -> None:
    with client:
        structlog.get_logger("app.redaction_test").info(
            "redaction_demo", token="DEMO-DO-NOT-USE", device_id="RTR-TEST"
        )

    output = capfd.readouterr().err
    event = json.loads(output)
    assert event["token"] == "***"
    assert event["device_id"] == "RTR-TEST"
    assert "DEMO-DO-NOT-USE" not in output


@pytest.mark.parametrize(
    "supplied_id,expected_id",
    [(None, None), ("failure-trace-401", "failure-trace-401"), ("invalid id", None)],
)
def test_unexpected_error_response_retains_request_id(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    supplied_id: str | None,
    expected_id: str | None,
) -> None:
    def fail_list(_repository: SQLAlchemyDeviceRepository) -> list[DeviceRecord]:
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(SQLAlchemyDeviceRepository, "list_devices", fail_list)
    headers = {"X-Request-ID": supplied_id} if supplied_id else {}
    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/devices", headers=headers)

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    request_id = response.headers["X-Request-ID"]
    if expected_id:
        assert request_id == expected_id
    else:
        assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    output = capfd.readouterr().err
    events = [json.loads(line) for line in output.splitlines() if line]
    assert [event["event"] for event in events] == [
        "request_failed", "request_completed"
    ]
    assert all(event["request_id"] == request_id for event in events)
    if supplied_id and expected_id is None:
        assert supplied_id not in output


def test_offline_transition_persists_exactly_one_alert(
    client: TestClient, db_session_factory: sessionmaker[Session]
) -> None:
    device = {
        "device_id": "RTR-TEST-201",
        "name": "test router",
        "device_type": "router",
        "ip_address": "192.0.2.10",
        "status": "online",
    }

    with client:
        response = client.post("/devices", json=device)
        assert response.status_code == 201
        assert response.json() == device

        duplicate = client.post("/devices", json=device)
        assert duplicate.status_code == 409
        assert duplicate.json() == {"detail": "Device RTR-TEST-201 already exists"}
        missing = client.get("/devices/unknown-404")
        assert missing.status_code == 404
        assert missing.json() == {"detail": "Device unknown-404 was not found"}

        for _ in range(2):
            response = client.patch(
                "/devices/RTR-TEST-201/status", json={"status": "offline"}
            )
            assert response.status_code == 200
            assert response.json() == {**device, "status": "offline"}

        alerts = client.get("/alerts")
        assert alerts.status_code == 200
        assert len(alerts.json()) == 1
        assert alerts.json()[0]["device_id"] == device["device_id"]

    with db_session_factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        persisted_device = repository.get_device(device["device_id"])
        persisted_alerts = repository.list_alerts()
        assert persisted_device is not None
        assert persisted_device.model_dump() == {**device, "status": "offline"}
        assert len(persisted_alerts) == 1
        assert persisted_alerts[0].model_dump(mode="json") == alerts.json()[0]


def test_registration_generates_id_and_persists(
    client: TestClient, db_session_factory: sessionmaker[Session]
) -> None:
    payload = {
        "name": "new router",
        "device_type": "router",
        "ip_address": "192.0.2.42",
    }

    with client:
        response = client.post("/devices", json=payload, headers={"X-Request-ID": "register-test"})
        assert response.status_code == 201
        assert response.headers["X-Request-ID"] == "register-test"
        device = response.json()
        assert str(UUID(device["device_id"])) == device["device_id"]
        assert device == {**payload, "status": "online", "device_id": device["device_id"]}
        assert client.get(f"/devices/{device['device_id']}").json() == device

    with db_session_factory() as session:
        stored = SQLAlchemyDeviceRepository(session).get_device(device["device_id"])
        assert stored is not None
        assert stored.model_dump() == device


@pytest.mark.parametrize(
    "field,value",
    [("name", ""), ("name", " \t "), ("device_type", "firewall"), ("ip_address", "999.1.1.1")],
)
def test_registration_rejects_invalid_fields(
    client: TestClient, field: str, value: str
) -> None:
    payload = {
        "name": "new router",
        "device_type": "router",
        "ip_address": "192.0.2.42",
        field: value,
    }
    with client:
        response = client.post("/devices", json=payload)
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]
        assert response.json()["detail"][0]["msg"]
        assert client.get("/devices").json() == []


def test_list_filters_existing_sqlite_devices(client: TestClient) -> None:
    devices = [
        {"device_id": "SW-02", "name": "Floor switch", "device_type": "switch",
         "ip_address": "192.0.2.2", "status": "online"},
        {"device_id": "RTR-03", "name": "Core router", "device_type": "router",
         "ip_address": "192.0.2.3", "status": "offline"},
        {"device_id": "RTR-01", "name": "Core router", "device_type": "router",
         "ip_address": "192.0.2.1", "status": "online"},
        {"device_id": "SRV-04", "name": "App server", "device_type": "server",
         "ip_address": "192.0.2.4", "status": "online"},
    ]
    cases = [
        ({"status": "online"}, ["RTR-01", "SRV-04", "SW-02"]),
        ({"status": "offline"}, ["RTR-03"]),
        ({"device_type": "router"}, ["RTR-01", "RTR-03"]),
        ({"device_type": "switch"}, ["SW-02"]),
        ({"device_type": "server"}, ["SRV-04"]),
        ({"search": "  cOrE  "}, ["RTR-01", "RTR-03"]),
        ({"search": "sw-02"}, ["SW-02"]),
        ({"search": "192.0.2.4"}, ["SRV-04"]),
        ({"search": "switch"}, ["SW-02"]),
        ({"search": "offline"}, ["RTR-03"]),
        ({"status": "online", "device_type": "router", "search": "core"}, ["RTR-01"]),
        ({"device_type": "router", "limit": 1, "offset": 1}, ["RTR-03"]),
        ({"search": "no-such-device"}, []),
    ]

    with client:
        for device in devices:
            assert client.post("/devices", json=device).status_code == 201
        for params, expected_ids in cases:
            response = client.get("/devices", params=params, headers={"X-Request-ID": "filter-test"})
            assert response.status_code == 200
            assert response.headers["X-Request-ID"] == "filter-test"
            assert [device["device_id"] for device in response.json()] == expected_ids


def test_analytics_empty_database(client: TestClient) -> None:
    with client:
        response = client.get("/analytics/devices")

    assert response.status_code == 200
    assert response.json() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "counts_by_device_type": [],
        "counts_by_status": [],
        "counts_by_type_and_status": [],
        "total_alerts": 0,
        "alerts_per_device": [],
        "repeated_alert_devices": [],
        "latest_alerts": [],
    }


def test_analytics_grouping_joins_and_latest(
    client: TestClient, db_session_factory: sessionmaker[Session],
    capfd: pytest.CaptureFixture[str],
) -> None:
    devices = [
        DeviceRow(device_id="R1", name="Core", device_type="router",
                  ip_address="192.0.2.1", status="online"),
        DeviceRow(device_id="R2", name="Branch", device_type="router",
                  ip_address="192.0.2.2", status="offline"),
        DeviceRow(device_id="S1", name="Switch", device_type="switch",
                  ip_address="192.0.2.3", status="online"),
        DeviceRow(device_id="L1", name="Legacy"),
    ]
    alerts = [
        AlertRow(id="a1", device_id="R1", message="old", severity="warning",
                 timestamp=datetime(2026, 1, 1)),
        AlertRow(id="a2", device_id="R1", message="tie lower", severity="warning",
                 timestamp=datetime(2026, 1, 2)),
        AlertRow(id="a3", device_id="R1", message="tie higher", severity="warning",
                 timestamp=datetime(2026, 1, 2)),
        AlertRow(id="a4", device_id="R2", message="latest", severity="warning",
                 timestamp=datetime(2026, 1, 3)),
        AlertRow(id="a5", device_id="missing", message="orphan", severity="warning",
                 timestamp=datetime(2026, 1, 4)),
    ]
    with db_session_factory() as session:
        session.add_all([*devices, *alerts])
        session.commit()

    def records() -> tuple[list[tuple], list[tuple]]:
        with db_session_factory() as session:
            device_rows = session.execute(
                select(DeviceRow.device_id, DeviceRow.name, DeviceRow.device_type,
                       DeviceRow.ip_address, DeviceRow.status).order_by(DeviceRow.device_id)
            ).all()
            alert_rows = session.execute(
                select(AlertRow.id, AlertRow.device_id, AlertRow.message,
                       AlertRow.severity, AlertRow.timestamp).order_by(AlertRow.id)
            ).all()
            return device_rows, alert_rows

    before = records()
    with client:
        response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-test"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-test"
    assert response.json() == {
        "total_devices": 4,
        "online_count": 2,
        "offline_count": 1,
        "counts_by_device_type": [
            {"device_type": None, "count": 1},
            {"device_type": "router", "count": 2},
            {"device_type": "switch", "count": 1},
        ],
        "counts_by_status": [
            {"status": None, "count": 1},
            {"status": "offline", "count": 1},
            {"status": "online", "count": 2},
        ],
        "counts_by_type_and_status": [
            {"device_type": None, "online_count": 0, "offline_count": 0},
            {"device_type": "router", "online_count": 1, "offline_count": 1},
            {"device_type": "switch", "online_count": 1, "offline_count": 0},
        ],
        "total_alerts": 5,
        "alerts_per_device": [
            {"device_id": "L1", "name": "Legacy", "alert_count": 0},
            {"device_id": "R1", "name": "Core", "alert_count": 3},
            {"device_id": "R2", "name": "Branch", "alert_count": 1},
            {"device_id": "S1", "name": "Switch", "alert_count": 0},
        ],
        "repeated_alert_devices": [
            {"device_id": "R1", "name": "Core", "alert_count": 3},
        ],
        "latest_alerts": [
            {"id": "a4", "device_id": "R2", "message": "latest",
             "severity": "warning", "timestamp": "2026-01-03T00:00:00Z"},
            {"id": "a3", "device_id": "R1", "message": "tie higher",
             "severity": "warning", "timestamp": "2026-01-02T00:00:00Z"},
        ],
    }
    events = [json.loads(line) for line in capfd.readouterr().err.splitlines() if line]
    assert any(event["event"] == "request_completed"
               and event["request_id"] == "analytics-test"
               and event["path"] == "/analytics/devices" for event in events)
    assert records() == before


def test_client_rolls_back_status_change_on_alert_failure(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    device = {
        "device_id": "RTR-ROLLBACK-201",
        "name": "test router",
        "device_type": "router",
        "ip_address": "192.0.2.11",
        "status": "online",
    }
    save_alert = SQLAlchemyDeviceRepository.save_alert

    def fail_after_saving(
        repository: SQLAlchemyDeviceRepository, alert: AlertResponse
    ) -> AlertResponse:
        save_alert(repository, alert)
        repository.session.flush()
        raise RuntimeError("simulated alert failure")

    with client:
        assert client.post("/devices", json=device).status_code == 201
        monkeypatch.setattr(SQLAlchemyDeviceRepository, "save_alert", fail_after_saving)
        with pytest.raises(RuntimeError, match="simulated alert failure"):
            client.patch("/devices/RTR-ROLLBACK-201/status", json={"status": "offline"})
        assert client.get("/devices/RTR-ROLLBACK-201").json() == device
        assert client.get("/alerts").json() == []

    with db_session_factory() as session:
        repository = SQLAlchemyDeviceRepository(session)
        persisted = repository.get_device(device["device_id"])
        assert persisted is not None
        assert persisted.model_dump() == device
        assert repository.list_alerts() == []
