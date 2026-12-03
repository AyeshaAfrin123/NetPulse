from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.models import AlertResponse, Device, DeviceCreate, DeviceResponse
from app.repositories.contracts import DeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


def test_complete_and_legacy_devices_round_trip(engine: Engine) -> None:
    legacy = Device(id="legacy", name="legacy router")
    complete = DeviceResponse(
        device_id="RTR-101",
        name="gateway",
        device_type="router",
        ip_address="192.168.1.10",
        status="online",
    )
    with Session(engine) as session:
        repository: DeviceRepository = SQLAlchemyDeviceRepository(session)
        assert repository.add_device(legacy) == legacy
        assert repository.add_device(complete) == complete
        session.commit()

    with Session(engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert repository.get_device("legacy") == legacy
        assert repository.get_device("RTR-101") == complete
        assert {device.name for device in repository.list_devices()} == {
            "legacy router", "gateway"
        }
        assert repository.get_device("missing") is None
        assert repository.update_status("missing", "offline") is None
        with pytest.raises(TypeError, match="complete device record"):
            repository.update_status("legacy", "offline")
        retrieved = repository.get_device("RTR-101")
        assert retrieved is not None
        retrieved.name = "not saved"
        assert repository.get_device("RTR-101") == complete
        updated = repository.update_status("RTR-101", "offline")
        assert updated == complete.model_copy(update={"status": "offline"})
        session.commit()

    with Session(engine) as session:
        assert SQLAlchemyDeviceRepository(session).get_device("RTR-101") == updated


def test_alerts_round_trip_with_utc_timestamp(engine: Engine) -> None:
    alert = AlertResponse(
        id="alert-uuid",
        device_id="RTR-101",
        message="Device RTR-101 went offline.",
        severity="warning",
        timestamp=datetime(2026, 12, 3, 10, tzinfo=timezone(timedelta(hours=2))),
    )
    with Session(engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert repository.list_alerts() == []
        assert repository.save_alert(alert) == alert
        session.commit()

    with Session(engine) as session:
        alerts = SQLAlchemyDeviceRepository(session).list_alerts()
        assert alerts == [alert]
        assert alerts[0].timestamp.utcoffset() == timedelta(0)
        alerts[0].message = "not saved"
        assert SQLAlchemyDeviceRepository(session).list_alerts() == [alert]


def test_status_change_and_alert_rollback_together(engine: Engine) -> None:
    with Session(engine) as session:
        DeviceService(SQLAlchemyDeviceRepository(session)).register(DeviceCreate(
            device_id="RTR-101",
            name="gateway",
            device_type="router",
            ip_address="192.168.1.10",
        ))
        session.commit()

    with Session(engine) as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        service.update_status("RTR-101", "offline")
        assert service.get("RTR-101").status == "offline"
        assert len(service.list_alerts()) == 1
        session.rollback()

    with Session(engine) as session:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        assert service.get("RTR-101").status == "online"
        assert service.list_alerts() == []
