"""Device-related application services."""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

from app.events import EventBus, create_offline_alert
from app.models import AlertResponse, DeviceCreate, DeviceResponse
from app.repositories.device_repository import InMemoryDeviceRepository


class DeviceAlreadyExistsError(Exception):
    """Raised when registering a device with an existing ID."""


class DeviceNotFoundError(Exception):
    """Raised when a requested device does not exist."""


class DeviceService:
    def __init__(
        self,
        repository: InMemoryDeviceRepository,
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
            raise DeviceAlreadyExistsError(
                f"Device {registered.device_id} already exists"
            )
        saved = self.repository.add_device(registered)
        if not isinstance(saved, DeviceResponse):
            raise TypeError("Repository returned an invalid device record")
        self.event_bus.publish("device.created", saved.model_dump())
        return saved

    def list(self) -> list[DeviceResponse]:
        devices = self.repository.list_devices()
        if any(not isinstance(device, DeviceResponse) for device in devices):
            raise TypeError("Repository contains an invalid device record")
        return devices

    def get(self, device_id: str) -> DeviceResponse:
        device = self.repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(f"Device {device_id} was not found")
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
            raise DeviceNotFoundError(f"Device {device_id} was not found")
        if not isinstance(current_device, DeviceResponse):
            raise TypeError("Repository returned an invalid device record")

        device = self.repository.update_status(device_id, status)
        if device is None:
            raise DeviceNotFoundError(f"Device {device_id} was not found")
        if current_device.status == "online" and device.status == "offline":
            create_offline_alert(self.repository, device_id)
        self.event_bus.publish("device.status_updated", device.model_dump())
        return device

    def list_alerts(self) -> list[AlertResponse]:
        return self.repository.list_alerts()
