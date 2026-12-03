"""In-memory repository for devices and alerts."""

from typing import Literal

from app.models import AlertResponse, DeviceResponse, StatusUpdate
from app.repositories.contracts import DeviceRecord


class InMemoryDeviceRepository:
    def __init__(self) -> None:
        self._devices: dict[str, DeviceRecord] = {}
        self._alerts: list[AlertResponse] = []

    def add_device(self, device: DeviceRecord) -> DeviceRecord:
        device_id = device.device_id if isinstance(device, DeviceResponse) else device.id
        stored_device = device.model_copy(deep=True)
        self._devices[device_id] = stored_device
        return stored_device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceRecord]:
        return [device.model_copy(deep=True) for device in self._devices.values()]

    def get_device(self, device_id: str) -> DeviceRecord | None:
        device = self._devices.get(device_id)
        return device.model_copy(deep=True) if device is not None else None

    def update_status(
        self,
        device_id: str,
        status: Literal["online", "offline"],
    ) -> DeviceResponse | None:
        device = self._devices.get(device_id)
        if device is None:
            return None
        if not isinstance(device, DeviceResponse):
            raise TypeError("Status updates require a complete device record")

        validated_status = StatusUpdate(status=status).status
        updated_device = device.model_copy(
            update={"status": validated_status},
            deep=True,
        )
        self._devices[device_id] = updated_device
        return updated_device.model_copy(deep=True)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        stored_alert = alert.model_copy(deep=True)
        self._alerts.append(stored_alert)
        return stored_alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        return [alert.model_copy(deep=True) for alert in self._alerts]

    def list(self) -> list[DeviceRecord]:
        return self.list_devices()

    def add(self, device: DeviceRecord) -> DeviceRecord:
        return self.add_device(device)


DeviceRepository = InMemoryDeviceRepository
