import asyncio
import json
import logging
from collections.abc import Iterator
from datetime import timedelta
from typing import Any, Literal
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlsplit

import pytest
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import Message

from app.container import get_device_service
from app.db import database
from app.main import app
from app.models import AlertResponse, DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.routes import devices
from app.routes.devices import DEFAULT_PAGE_SIZE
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
    request_headers: list[tuple[bytes, bytes]] | None = None,
) -> tuple[int, dict[str, Any]]:
    async def send_request() -> tuple[int, dict[str, Any]]:
        messages: list[Message] = sent_messages if sent_messages is not None else []
        body = json.dumps(payload).encode() if payload is not None else b""
        parsed_path = urlsplit(path)
        headers = [(b"content-type", b"application/json")]
        if request_headers is not None:
            headers.extend(request_headers)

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
                "path": parsed_path.path,
                "raw_path": parsed_path.path.encode(),
                "query_string": parsed_path.query.encode(),
                "root_path": "",
                "headers": headers,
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


def test_list_devices_filters_sorts_and_paginates(
    device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)
    devices_to_register = [
        ("SW-02", "Floor switch", "switch", "10.0.0.2", "online"),
        ("RTR-03", "Core router", "router", "10.0.0.3", "offline"),
        ("RTR-01", "Core router", "router", "10.0.0.1", "online"),
        ("SRV-04", "App server", "server", "10.0.0.4", "online"),
    ]
    for device_id, name, device_type, ip_address, status in devices_to_register:
        device_service.register(
            DeviceCreate(
                device_id=device_id,
                name=name,
                device_type=device_type,
                ip_address=ip_address,
                status=status,
            )
        )

    status_code, all_devices = request("GET", "/devices")
    assert status_code == 200
    assert [device["device_id"] for device in all_devices] == [
        "RTR-01", "RTR-03", "SRV-04", "SW-02"
    ]

    status_code, filtered_devices = request(
        "GET",
        "/devices?status=online&device_type=router&search=CORE",
    )
    assert status_code == 200
    assert [device["device_id"] for device in filtered_devices] == ["RTR-01"]

    status_code, page = request("GET", "/devices?offset=1&limit=2")
    assert status_code == 200
    assert [device["device_id"] for device in page] == ["RTR-03", "SRV-04"]

    status_code, offset_page = request("GET", "/devices?offset=1")
    assert status_code == 200
    assert [device["device_id"] for device in offset_page] == [
        "RTR-03", "SRV-04", "SW-02"
    ]


def test_offset_without_limit_uses_default_page_size(
    device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)
    for index in range(DEFAULT_PAGE_SIZE + 2):
        device_service.register(make_device(f"PAGE-{index:03d}"))

    status_code, page = request("GET", "/devices?offset=1")

    assert status_code == 200
    assert len(page) == DEFAULT_PAGE_SIZE
    assert [device["device_id"] for device in page] == [
        f"PAGE-{index:03d}" for index in range(1, DEFAULT_PAGE_SIZE + 1)
    ]


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_list_devices_rejects_invalid_pagination(
    query: str, device_service: DeviceService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(app.dependency_overrides, get_device_service, lambda: device_service)

    status_code, response = request("GET", f"/devices?{query}")

    assert status_code == 422
    assert "detail" in response


def test_request_id_is_returned_and_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    messages: list[Message] = []
    with caplog.at_level(logging.INFO, logger="app.main"):
        status_code, _ = request(
            "GET",
            "/health",
            sent_messages=messages,
            request_headers=[(b"x-request-id", b"request-123")],
        )

    response_start = next(message for message in messages if message["type"] == "http.response.start")
    response_headers = dict(response_start["headers"])
    assert status_code == 200
    assert response_headers[b"x-request-id"] == b"request-123"
    assert any(
        record.message == "request completed"
        and getattr(record, "request_id", None) == "request-123"
        for record in caplog.records
    )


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
