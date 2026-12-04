from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import scripts.seed_devices as seed_devices
from app.db.models import DeviceRow


def test_seed_devices_is_idempotent_and_preserves_existing_rows(
    engine, monkeypatch
) -> None:
    monkeypatch.setattr(seed_devices, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(seed_devices, "engine", engine)
    with Session(engine) as session:
        session.add_all(
            [
                DeviceRow(
                    device_id="existing-name-id",
                    name="Cisco-Core-Router-01",
                    device_type="router",
                    ip_address="198.51.100.10",
                    status="offline",
                ),
                DeviceRow(
                    device_id="existing-ip-id",
                    name="Existing switch",
                    device_type="switch",
                    ip_address="10.20.60.22",
                    status="offline",
                ),
                DeviceRow(
                    device_id="legacy-550e8400-e29b-41d4-a716-446655440000",
                    name="Unrelated existing device",
                    device_type="server",
                    ip_address="192.0.2.90",
                    status="online",
                ),
            ]
        )
        session.commit()

    assert seed_devices.seed_devices() == (13, 2)
    assert seed_devices.seed_devices() == (0, 15)

    with Session(engine) as session:
        rows = session.scalars(select(DeviceRow)).all()
    assert len(rows) == 16
    assert {
        row.device_id: (row.name, row.device_type, row.ip_address, row.status)
        for row in rows
        if row.device_id.startswith("existing-")
        or row.device_id.startswith("legacy-")
    } == {
        "existing-name-id": (
            "Cisco-Core-Router-01", "router", "198.51.100.10", "offline"
        ),
        "existing-ip-id": (
            "Existing switch", "switch", "10.20.60.22", "offline"
        ),
        "legacy-550e8400-e29b-41d4-a716-446655440000": (
            "Unrelated existing device", "server", "192.0.2.90", "online"
        ),
    }

    seeded = [row for row in rows if row.device_id not in {
        "existing-name-id",
        "existing-ip-id",
        "legacy-550e8400-e29b-41d4-a716-446655440000",
    }]
    assert len(seeded) == 13
    assert sum(row.device_type == "router" for row in seeded) == 4
    assert sum(row.device_type == "switch" for row in seeded) == 4
    assert sum(row.device_type == "server" for row in seeded) == 5


def test_seed_devices_inserts_the_exact_dataset(engine, monkeypatch) -> None:
    monkeypatch.setattr(seed_devices, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(seed_devices, "engine", engine)

    assert seed_devices.seed_devices() == (15, 0)

    with Session(engine) as session:
        rows = session.scalars(select(DeviceRow)).all()
    assert {
        (row.name, row.device_type, row.ip_address, row.status)
        for row in rows
    } == {
        ("Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
        ("Branch-Router-02", "router", "192.168.60.12", "offline"),
        ("Office-Router-03", "router", "192.168.60.13", "online"),
        ("Edge-Router-04", "router", "192.168.60.14", "online"),
        ("Lab-Router-05", "router", "192.168.60.15", "offline"),
        ("Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
        ("Floor-Switch-02", "switch", "10.20.60.22", "online"),
        ("Branch-Switch-03", "switch", "10.20.60.23", "offline"),
        ("Lab-Switch-04", "switch", "10.20.60.24", "online"),
        ("Access-Switch-05", "switch", "10.20.60.25", "online"),
        ("App-Server-01", "server", "172.16.60.31", "online"),
        ("Database-Server-02", "server", "172.16.60.32", "online"),
        ("Backup-Server-03", "server", "172.16.60.33", "offline"),
        ("File-Server-04", "server", "172.16.60.34", "online"),
        ("Monitoring-Server-05", "server", "172.16.60.35", "online"),
    }
