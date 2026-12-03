"""Domain and API models."""

from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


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

    device_id: str | None = None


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
