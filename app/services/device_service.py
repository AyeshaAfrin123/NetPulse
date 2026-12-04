"""Device-related application services."""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

import structlog

from app.events import EventBus, create_offline_alert
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceSummary
from app.repositories.contracts import DeviceRepository

logger = structlog.get_logger(__name__)


class DeviceAlreadyExistsError(Exception):
    """Raised when registering a device with an existing ID."""

    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        super().__init__(f"Device {device_id} already exists")


class DeviceNotFoundError(Exception):
    """Raised when a requested device does not exist."""

    def __init__(self, device_id: str) -> None:
        self.device_id = device_id
        super().__init__(f"Device {device_id} was not found")


class DeviceService:
    def __init__(
        self,
        repository: DeviceRepository,
        event_bus: EventBus | None = None,
    ) -> None:
        self.repository = repository
        self.event_bus = event_bus or EventBus()

    def register(self, device: DeviceCreate) -> DeviceResponse:
        device_id = device.device_id or str(uuid4())
        registered = DeviceResponse(
            device_id=device_id,
            **device.model_dump(exclude={"device_id"}),
        )
        if self.repository.get_device(registered.device_id) is not None:
            raise DeviceAlreadyExistsError(registered.device_id)
        saved = self.repository.add_device(registered)
        if not isinstance(saved, DeviceResponse):
            raise TypeError("Repository returned an invalid device record")
        self.event_bus.publish("device.created", saved.model_dump())
        logger.info("device_registered", device_id=saved.device_id)
        return saved

    def list(
        self,
        *,
        status: Literal["online", "offline"] | None = None,
        device_type: Literal["router", "switch", "server"] | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[DeviceResponse]:
        devices = self.repository.list_devices()
        if any(not isinstance(device, DeviceResponse) for device in devices):
            raise TypeError("Repository contains an invalid device record")
        if status is not None:
            devices = [device for device in devices if device.status == status]
        if device_type is not None:
            devices = [
                device for device in devices if device.device_type == device_type
            ]
        search_term = search.casefold().strip() if search is not None else ""
        if search_term:
            devices = [
                device
                for device in devices
                if search_term
                in " ".join(
                    (
                        device.device_id,
                        device.name,
                        device.device_type,
                        device.ip_address,
                        device.status,
                    )
                ).casefold()
            ]
        devices.sort(key=lambda device: device.device_id)
        if limit is None:
            return devices[offset:]
        return devices[offset : offset + limit]

    def get_device_summary(self) -> DeviceSummary:
        devices = self.list()
        status_counts = {"online": 0, "offline": 0}
        device_types = set()
        for device in devices:
            status_counts[device.status] += 1
            device_types.add(device.device_type)
        return DeviceSummary(
            total_devices=len(devices),
            online_count=status_counts["online"],
            offline_count=status_counts["offline"],
            device_types=sorted(device_types),
        )

    def get(self, device_id: str) -> DeviceResponse:
        device = self.repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        if not isinstance(device, DeviceResponse):
            raise TypeError("Repository returned an invalid device record")
        return device

    def update_status(
        self,
        device_id: str,
        status: Literal["online", "offline"],
    ) -> DeviceResponse:
        current_device = self.repository.get_device(device_id)
        if current_device is None:
            raise DeviceNotFoundError(device_id)
        if not isinstance(current_device, DeviceResponse):
            raise TypeError("Repository returned an invalid device record")

        device = self.repository.update_status(device_id, status)
        if device is None:
            raise DeviceNotFoundError(device_id)
        if current_device.status == "online" and device.status == "offline":
            create_offline_alert(self.repository, device_id)
            logger.info("offline_alert_created", device_id=device_id)
        self.event_bus.publish("device.status_updated", device.model_dump())
        if current_device.status != device.status:
            logger.info(
                "device_status_changed",
                device_id=device.device_id,
                status=device.status,
            )
        return device

    def list_alerts(self) -> list[AlertResponse]:
        return self.repository.list_alerts()
