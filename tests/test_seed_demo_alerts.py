from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import scripts.seed_demo_alerts as demo
from app.db.models import AlertRow, DeviceRow
from app.repositories.analytics_repository import AnalyticsRepository


def test_demo_seed_is_repeatable_reversible_and_visible_in_analytics(
    engine, monkeypatch
) -> None:
    monkeypatch.setattr(demo, "SessionLocal", sessionmaker(bind=engine))
    with Session(engine) as session:
        session.add_all([
            DeviceRow(device_id="a", name="Existing", device_type="router",
                      ip_address="192.0.2.1", status="offline"),
            DeviceRow(device_id="b", name="Unused", device_type="switch",
                      ip_address="192.0.2.2", status="online"),
            AlertRow(id="ordinary", device_id="a", message="[DEMO H7] Other alert",
                     severity="warning", timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc)),
        ])
        session.commit()

    assert demo.seed_demo_alerts() == (2, 0)
    assert demo.seed_demo_alerts() == (0, 2)
    with Session(engine) as session:
        analytics = AnalyticsRepository(session).device_analytics()
        assert analytics.total_alerts == 3
        assert [(d.device_id, d.name, d.alert_count) for d in analytics.repeated_alert_devices] == [
            ("b", "Unused", 2)
        ]
        assert next(a.id for a in analytics.latest_alerts if a.device_id == "b") == demo.DEMO_ALERTS[1][0]
        assert {d.device_id: d.alert_count for d in analytics.alerts_per_device} == {"a": 1, "b": 2}

    assert demo.cleanup_demo_alerts() == 2
    assert demo.cleanup_demo_alerts() == 0
    with Session(engine) as session:
        assert session.scalars(select(AlertRow.id)).all() == ["ordinary"]
        assert [(d.device_id, d.status) for d in session.scalars(select(DeviceRow).order_by(DeviceRow.device_id))] == [
            ("a", "offline"), ("b", "online")
        ]


def test_demo_seed_restores_missing_alert_on_same_device(engine, monkeypatch) -> None:
    monkeypatch.setattr(demo, "SessionLocal", sessionmaker(bind=engine))
    with Session(engine) as session:
        session.add(DeviceRow(device_id="b", name="Original"))
        session.commit()
    assert demo.seed_demo_alerts() == (2, 0)
    with Session(engine) as session:
        session.delete(session.get(AlertRow, demo.DEMO_ALERTS[0][0]))
        session.add(DeviceRow(device_id="a", name="New"))
        session.commit()
    assert demo.seed_demo_alerts() == (1, 1)
    with Session(engine) as session:
        assert {row.device_id for row in session.scalars(select(AlertRow))} == {"b"}


def test_demo_seed_rejects_empty_database_and_id_collision(engine, monkeypatch) -> None:
    monkeypatch.setattr(demo, "SessionLocal", sessionmaker(bind=engine))
    with pytest.raises(ValueError, match="existing device"):
        demo.seed_demo_alerts()
    with Session(engine) as session:
        session.add(DeviceRow(device_id="a", name="Device"))
        session.add(AlertRow(id=demo.DEMO_ALERTS[0][0], device_id="a",
                             message="Real alert", severity="warning",
                             timestamp=datetime(2024, 1, 1, tzinfo=timezone.utc)))
        session.commit()
    with pytest.raises(ValueError, match="non-demo alert"):
        demo.seed_demo_alerts()
    assert demo.cleanup_demo_alerts() == 0
    with Session(engine) as session:
        assert session.get(AlertRow, demo.DEMO_ALERTS[0][0]).message == "Real alert"
        assert len(session.scalars(select(AlertRow)).all()) == 1
