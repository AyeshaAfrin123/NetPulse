"""Domain and API models."""

from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Device(BaseModel):
    id: str
    name: str


class _DeviceFields(BaseModel):
    name: str
    device_type: Literal["router", "switch", "server"]
    ip_address: str
    status: Literal["online", "offline"] = "online"
    @field_validator("ip_address")
    @classmethod
    def validate_ipv4(cls, value: str) -> str:
        try:
            return str(IPv4Address(value))
        except ValueError as exc:
            raise ValueError("ip_address must be a valid IPv4 address") from exc


class DeviceCreate(_DeviceFields):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "device_id": "RTR-101",
                    "name": "gateway",
                    "device_type": "router",
                    "ip_address": "192.168.1.10",
                    "status": "online",
                }
            ]
        }
    )

    name: str = Field(min_length=1)
    device_id: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value


class DeviceResponse(_DeviceFields):
    device_id: str


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[str]


class StatusUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "offline"}]}
    )

    status: Literal["online", "offline"]


class AlertResponse(BaseModel):
    id: str
    device_id: str
    message: str
    severity: str
    timestamp: datetime


class DeviceTypeCount(BaseModel):
    device_type: str | None
    count: int


class DeviceStatusCount(BaseModel):
    status: str | None
    count: int


class DeviceTypeStatusCount(BaseModel):
    device_type: str | None
    online_count: int
    offline_count: int


class DeviceAlertCount(BaseModel):
    device_id: str
    name: str
    alert_count: int


class DeviceAnalytics(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    counts_by_device_type: list[DeviceTypeCount]
    counts_by_status: list[DeviceStatusCount]
    counts_by_type_and_status: list[DeviceTypeStatusCount]
    total_alerts: int
    alerts_per_device: list[DeviceAlertCount]
    repeated_alert_devices: list[DeviceAlertCount]
    latest_alerts: list[AlertResponse]
