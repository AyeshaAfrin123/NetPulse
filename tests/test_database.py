import asyncio
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import Engine, create_engine, inspect, select
from sqlalchemy.orm import Session

from app import main
from app.container import get_device_service
from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.models import DeviceCreate


@pytest.mark.parametrize("failure", [None, "handler", "commit"])
def test_session_transaction_lifecycle(
    monkeypatch: pytest.MonkeyPatch, failure: str | None, engine: Engine
) -> None:
    session = Session(engine)
    tracked_session = Mock(wraps=session)
    monkeypatch.setattr(database, "SessionLocal", Mock(return_value=tracked_session))
    if failure == "commit":
        tracked_session.commit.side_effect = RuntimeError("commit failed")

    def run_transaction() -> None:
        with contextmanager(database.get_session)() as active_session:
            active_session.add(DeviceRow(
                device_id="RTR-101",
                name="gateway",
                device_type="router",
                ip_address="192.168.1.10",
                status="online",
            ))
            active_session.flush()
            if failure == "handler":
                raise RuntimeError("handler failed")

    try:
        if failure is None:
            run_transaction()
            tracked_session.commit.assert_called_once_with()
            tracked_session.rollback.assert_not_called()
        else:
            with pytest.raises(RuntimeError, match=f"{failure} failed"):
                run_transaction()
            tracked_session.rollback.assert_called_once_with()
            if failure == "handler":
                tracked_session.commit.assert_not_called()
            else:
                tracked_session.commit.assert_called_once_with()
        tracked_session.close.assert_called_once_with()

        with Session(engine) as verification:
            assert (verification.get(DeviceRow, "RTR-101") is not None) == (
                failure is None
            )
    finally:
        session.close()


def test_startup_creates_tables(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'startup.db'}")
    monkeypatch.setattr(main, "engine", engine)

    async def start_application() -> None:
        async with main.app.router.lifespan_context(main.app):
            assert set(inspect(engine).get_table_names()) == {"devices", "alerts"}

    try:
        assert inspect(engine).get_table_names() == []
        asyncio.run(start_application())
    finally:
        engine.dispose()


def test_unit_of_work_rolls_back_status_and_alert(
    engine: Engine,
) -> None:
    unit_of_work = contextmanager(database.get_session)

    with unit_of_work() as session:
        get_device_service(session).register(DeviceCreate(
            device_id="RTR-101",
            name="gateway",
            device_type="router",
            ip_address="192.168.1.10",
        ))

    with pytest.raises(RuntimeError, match="failure before commit"):
        with unit_of_work() as session:
            service = get_device_service(session)
            service.update_status("RTR-101", "offline")
            service.update_status("RTR-101", "offline")
            session.flush()
            assert service.get("RTR-101").status == "offline"
            alerts = service.list_alerts()
            assert len(alerts) == 1
            assert alerts[0].device_id == "RTR-101"
            raise RuntimeError("failure before commit")

    with Session(engine) as verification:
        device = verification.get(DeviceRow, "RTR-101")
        assert device is not None
        assert device.status == "online"
        assert verification.scalars(select(AlertRow)).all() == []
