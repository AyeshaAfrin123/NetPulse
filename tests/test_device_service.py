import asyncio
import json
from datetime import timedelta
from typing import Any, Literal
from unittest.mock import AsyncMock

import pytest
from starlette.types import Message

from app.main import app
from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes import devices
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def device_service() -> DeviceService:
    repository = InMemoryDeviceRepository()
    return DeviceService(repository)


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
    method: str, path: str, payload: dict[str, str] | None = None
) -> tuple[int, dict[str, Any]]:
    async def send_request() -> tuple[int, dict[str, Any]]:
        messages: list[Message] = []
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
    monkeypatch.setattr(devices, "device_service", device_service)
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
    monkeypatch.setattr(devices, "device_service", device_service)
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
    monkeypatch.setattr(devices, "device_service", device_service)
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
    monkeypatch.setattr(devices, "device_service", device_service)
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
