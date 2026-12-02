from datetime import timedelta

import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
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
    status: str = "online",
) -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="gateway",
        device_type="router",
        ip_address="192.168.1.10",
        status=status,
    )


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
