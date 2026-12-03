"""Repository contracts used by application services."""

from typing import Literal, Protocol

from app.models import AlertResponse, Device, DeviceResponse

DeviceRecord = Device | DeviceResponse


class DeviceRepository(Protocol):
    def add_device(self, device: DeviceRecord) -> DeviceRecord: ...

    def list_devices(self) -> list[DeviceRecord]: ...

    def get_device(self, device_id: str) -> DeviceRecord | None: ...

    def update_status(
        self,
        device_id: str,
        status: Literal["online", "offline"],
    ) -> DeviceResponse | None: ...

    def save_alert(self, alert: AlertResponse) -> AlertResponse: ...

    def list_alerts(self) -> list[AlertResponse]: ...
