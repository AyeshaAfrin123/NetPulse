"""Application event types and an in-memory event bus."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.models import AlertResponse
from app.repositories.device_repository import InMemoryDeviceRepository


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[dict[str, Any]], None]]] = {}

    def subscribe(
        self,
        event_type: str,
        handler: Callable[[dict[str, Any]], None],
    ) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        for handler in self._handlers.get(event_type, []):
            handler(payload)


def create_offline_alert(
    repository: InMemoryDeviceRepository,
    device_id: str,
) -> None:
    alert = AlertResponse(
        id=str(uuid4()),
        device_id=device_id,
        message=f"Device {device_id} went offline.",
        severity="warning",
        timestamp=datetime.now(timezone.utc),
    )
    repository.save_alert(alert)
