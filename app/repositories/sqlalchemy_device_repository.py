"""SQLAlchemy implementation of the device and alert repository contract."""

from datetime import timezone
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, Device, DeviceResponse, StatusUpdate
from app.repositories.contracts import DeviceRecord


class SQLAlchemyDeviceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def _to_device(row: DeviceRow) -> DeviceRecord:
        if row.device_type is None and row.ip_address is None and row.status is None:
            return Device(id=row.device_id, name=row.name)
        return DeviceResponse.model_validate(row, from_attributes=True)

    def add_device(self, device: DeviceRecord) -> DeviceRecord:
        if isinstance(device, DeviceResponse):
            row = DeviceRow(**device.model_dump())
        else:
            row = DeviceRow(device_id=device.id, name=device.name)
        self.session.add(row)
        return self._to_device(row)

    def list_devices(self) -> list[DeviceRecord]:
        return [
            self._to_device(row)
            for row in self.session.scalars(select(DeviceRow))
        ]

    def get_device(self, device_id: str) -> DeviceRecord | None:
        row = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        return self._to_device(row) if row is not None else None

    def update_status(
        self,
        device_id: str,
        status: Literal["online", "offline"],
    ) -> DeviceResponse | None:
        row = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None
        if not isinstance(self._to_device(row), DeviceResponse):
            raise TypeError("Status updates require a complete device record")
        row.status = StatusUpdate(status=status).status
        return DeviceResponse.model_validate(row, from_attributes=True)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        timestamp = alert.timestamp
        if timestamp.tzinfo is not None:
            timestamp = timestamp.astimezone(timezone.utc)
        self.session.add(AlertRow(
            **alert.model_dump(exclude={"timestamp"}),
            timestamp=timestamp,
        ))
        return alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        alerts = []
        for row in self.session.scalars(select(AlertRow)):
            # SQLite drops timezone metadata; stored timestamps represent UTC.
            timestamp = row.timestamp.replace(tzinfo=timezone.utc)
            alerts.append(AlertResponse(
                id=row.id,
                device_id=row.device_id,
                message=row.message,
                severity=row.severity,
                timestamp=timestamp,
            ))
        return alerts
