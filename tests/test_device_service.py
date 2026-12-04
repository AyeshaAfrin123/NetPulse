import asyncio
import json
import logging
from collections.abc import Iterator
from datetime import timedelta
from typing import Any, Literal
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import Message

from app.container import get_device_service
from app.db import database
from app.logging_config import configure_logging
from app.main import app
from app.models import AlertResponse, DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.routes import devices
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture(params=["memory", "sqlalchemy"])
def device_service(
    request: pytest.FixtureRequest, db_session_factory: sessionmaker[Session]
) -> Iterator[DeviceService]:
    if request.param == "memory":
        yield DeviceService(InMemoryDeviceRepository())
        return

    with db_session_factory() as session:
        yield DeviceService(SQLAlchemyDeviceRepository(session))


def make_device(
    device_id: str,
    *,
    status: Literal["online", "offline"] = "online",
    device_type: Literal["router", "switch", "server"] = "router",
) -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="gateway",
        device_type=device_type,
        ip_address="192.168.1.10",
        status=status,
    )


def request(
    method: str,
    path: str,
    payload: dict[str, str] | None = None,
    *,
    sent_messages: list[Message] | None = None,
) -> tuple[int, dict[str, Any]]:
    async def send_request() -> tuple[int, dict[str, Any]]:
        messages: list[Message] = sent_messages if sent_messages is not None else []
        body = json.dumps(payload).encode() if payload is not None else b""

        async def receive() -> Message:
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: Message) -> None:
            messages.append(message)

        await app(
            {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": method,
                "scheme": "http",
                "path": path,
                "raw_path": path.encode(),
                "query_string": b"",
                "root_path": "",
                "headers": [(b"content-type", b"application/json")],
                "server": ("testserver", 80),
                "client": ("testclient", 1234),
            },
            receive,
            send,
        )
        return messages[0]["status"], json.loads(messages[1]["body"])

    return asyncio.run(send_request())


def test_register_list_and_get_device(device_service: DeviceService) -> None:
    created = device_service.register(make_device("RTR-101"))

    assert created.device_id == "RTR-101"
    assert created.status == "online"
    assert device_service.list() == [created]
    assert device_service.get("RTR-101") == created


def test_registration_and_unknown_device_events_are_logged(
    device_service: DeviceService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.services.device_service")

    device_service.register(make_device("RTR-LOG-101"))
    with pytest.raises(DeviceNotFoundError):
        device_service.get("unknown\nforged-log-line")
    with pytest.raises(DeviceNotFoundError):
        device_service.update_status("unknown-update", "offline")

    assert [
        (record.levelno, record.getMessage()) for record in caplog.records
    ] == [
        (logging.INFO, "device.registered device_id='RTR-LOG-101'"),
        (logging.WARNING, "device.not_found device_id='unknown\\nforged-log-line'"),
        (logging.WARNING, "device.not_found device_id='unknown-update'"),
    ]


def test_configure_logging_is_idempotent_and_preserves_existing_handlers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root_logger = logging.getLogger()
    existing_handler = logging.StreamHandler()
    monkeypatch.setattr(root_logger, "handlers", [existing_handler])
    monkeypatch.setattr(root_logger, "level", logging.WARNING)

    configure_logging()
    configured_handlers = tuple(root_logger.handlers)

    assert root_logger.level == logging.INFO
    assert existing_handler in root_logger.handlers
    assert len(root_logger.handlers) == 2

    configure_logging()
    assert tuple(root_logger.handlers) == configured_handlers


def test_register_duplicate_device_id_raises(
    device_service: DeviceService,
) -> None:
    device_service.register(make_device("RTR-101"))

    with pytest.raises(DeviceAlreadyExistsError):
        device_service.register(make_device("RTR-101"))


def test_missing_device_raises(device_service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        device_service.get("missing")

    with pytest.raises(DeviceNotFoundError):
        device_service.update_status("missing", "offline")


def test_device_summary_counts_and_sorts_types(device_service: DeviceService) -> None:
    assert device_service.get_device_summary().model_dump() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }

    device_service.register(make_device("switch", device_type="switch"))
    device_service.register(make_device("router-1", device_type="router"))
    device_service.register(
        make_device("router-2", device_type="router", status="offline")
    )
    device_service.update_status("switch", "offline")

    assert device_service.get_device_summary().model_dump() == {
        "total_devices": 3,
        "online_count": 1,
        "offline_count": 2,
        "device_types": ["router", "switch"],
    }


def test_summary_route_and_device_route(
    device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)
    device_service.register(make_device("RTR-101"))

    status, summary = request("GET", "/devices/summary")
    assert status == 200
    assert summary == {
        "total_devices": 1,
        "online_count": 1,
        "offline_count": 0,
        "device_types": ["router"],
    }

    status, device = request("GET", "/devices/RTR-101")
    assert status == 200
    assert device["device_id"] == "RTR-101"


def test_domain_errors_and_validation_responses(
    device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)
    device_service.register(make_device("RTR-101"))

    assert request("POST", "/devices", {
        "device_id": "RTR-101",
        "name": "gateway",
        "device_type": "router",
        "ip_address": "192.168.1.10",
    }) == (409, {"detail": "Device RTR-101 already exists"})

    assert request("GET", "/devices/missing") == (
        404, {"detail": "Device missing was not found"}
    )
    assert request("PATCH", "/devices/missing/status", {"status": "offline"}) == (
        404, {"detail": "Device missing was not found"}
    )
    status, response = request("PATCH", "/devices/RTR-101/status", {"status": "invalid"})
    assert status == 422
    assert response["detail"][0]["loc"] == ["body", "status"]


def test_probe_is_simulated_and_does_not_change_device_or_alerts(
    device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)
    device = device_service.register(make_device("RTR-101", status="offline"))
    alerts = device_service.list_alerts()

    assert request("GET", "/devices/RTR-101/probe") == (
        200, {"device_id": "RTR-101", "reachable": True, "simulated": True}
    )
    assert device_service.get("RTR-101") == device
    assert device_service.list_alerts() == alerts


def test_probe_missing_device_does_not_run_simulation(
    device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)
    probe = AsyncMock()
    monkeypatch.setattr(devices, "simulate_device_probe", probe)

    assert request("GET", "/devices/missing/probe") == (
        404, {"detail": "Device missing was not found"}
    )
    probe.assert_not_awaited()


def test_offline_alert_only_created_for_online_to_offline_transition(
    device_service: DeviceService,
) -> None:
    initially_offline = device_service.register(
        make_device("RTR-101", status="offline")
    )
    assert device_service.list_alerts() == []

    device_service.update_status(initially_offline.device_id, "offline")
    assert device_service.list_alerts() == []

    online = device_service.register(make_device("RTR-102"))
    device_service.update_status(online.device_id, "offline")
    alerts = device_service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == online.device_id
    assert "went offline" in alerts[0].message
    assert alerts[0].timestamp.utcoffset() == timedelta(0)

    device_service.update_status(online.device_id, "offline")
    assert len(device_service.list_alerts()) == 1


@pytest.mark.parametrize("path", ["/devices", "/alerts"])
def test_commit_failure_prevents_success_response(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    session = Mock()
    session.scalars.return_value = []
    session.commit.side_effect = RuntimeError("commit failed")
    monkeypatch.setattr(database, "SessionLocal", Mock(return_value=session))
    messages: list[Message] = []

    with pytest.raises(RuntimeError, match="commit failed"):
        request("GET", path, sent_messages=messages)

    assert messages[0]["type"] == "http.response.start"
    assert messages[0]["status"] == 500
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()


def test_database_backed_routes_commit_across_requests(
    db_session_factory: sessionmaker[Session],
) -> None:
    payload = make_device("RTR-101").model_dump()
    assert request("POST", "/devices", payload) == (201, payload)
    assert request("GET", "/devices") == (200, [payload])
    assert request("GET", "/devices/RTR-101") == (200, payload)
    assert request("GET", "/health") == (200, {"status": "ok"})
    assert request("POST", "/devices", payload) == (
        409, {"detail": "Device RTR-101 already exists"}
    )
    for method, path, body in (
        ("GET", "/devices/missing", None),
        ("PATCH", "/devices/missing/status", {"status": "offline"}),
        ("GET", "/devices/missing/probe", None),
    ):
        assert request(method, path, body) == (
            404, {"detail": "Device missing was not found"}
        )
    assert request("POST", "/devices", {**payload, "ip_address": "invalid"})[0] == 422
    assert request("PATCH", "/devices/RTR-101/status", {"status": "invalid"})[0] == 422

    offline = {**payload, "status": "offline"}
    assert request("PATCH", "/devices/RTR-101/status", {"status": "offline"}) == (
        200, offline
    )
    status, alerts = request("GET", "/alerts")
    assert status == 200 and len(alerts) == 1
    assert alerts[0]["device_id"] == "RTR-101"
    assert alerts[0]["severity"] == "warning"
    assert request("GET", "/devices/summary") == (200, {
        "total_devices": 1,
        "online_count": 0,
        "offline_count": 1,
        "device_types": ["router"],
    })
    assert request("GET", "/devices/RTR-101/probe") == (
        200, {"device_id": "RTR-101", "reachable": True, "simulated": True}
    )
    assert request("GET", "/devices/RTR-101") == (200, offline)
    assert request("PATCH", "/devices/RTR-101/status", {"status": "offline"}) == (
        200, offline
    )
    initially_offline = make_device("RTR-102", status="offline").model_dump()
    assert request("POST", "/devices", initially_offline) == (201, initially_offline)
    assert request("GET", "/alerts") == (200, alerts)

    with db_session_factory() as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        assert service.get("RTR-101").model_dump() == offline
        assert len(service.list_alerts()) == 1


def test_alert_failure_rolls_back_request_status_change(
    db_session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = make_device("RTR-101").model_dump()
    assert request("POST", "/devices", payload) == (201, payload)
    save_alert = SQLAlchemyDeviceRepository.save_alert

    def fail_after_saving(
        repository: SQLAlchemyDeviceRepository, alert: AlertResponse
    ) -> AlertResponse:
        save_alert(repository, alert)
        repository.session.flush()
        raise RuntimeError("alert persistence failed")

    monkeypatch.setattr(SQLAlchemyDeviceRepository, "save_alert", fail_after_saving)
    messages: list[Message] = []
    with pytest.raises(RuntimeError, match="alert persistence failed"):
        request(
            "PATCH", "/devices/RTR-101/status", {"status": "offline"},
            sent_messages=messages,
        )
    assert messages[0]["status"] == 500
    assert request("GET", "/devices/RTR-101") == (200, payload)
    assert request("GET", "/alerts") == (200, [])
