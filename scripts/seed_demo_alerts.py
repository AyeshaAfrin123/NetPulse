"""Seed or remove two marked Hands-on 7 demonstration alerts."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, exists, select

from app.db.database import SessionLocal, engine
from app.db.models import AlertRow, DeviceRow

DEMO_ALERTS = (
    ("netpulse-h7-demo-alert-01", "[DEMO H7] Link interruption demonstration"),
    ("netpulse-h7-demo-alert-02", "[DEMO H7] Repeated link interruption demonstration"),
)


def seed_demo_alerts() -> tuple[int, int]:
    with SessionLocal.begin() as session:
        existing = {
            row.id: row
            for row in session.scalars(
                select(AlertRow).where(AlertRow.id.in_([item[0] for item in DEMO_ALERTS]))
            )
        }
        for alert_id, message in DEMO_ALERTS:
            if alert_id in existing and existing[alert_id].message != message:
                raise ValueError(f"Alert ID {alert_id} is already used by a non-demo alert")

        device_ids = {row.device_id for row in existing.values()}
        if len(device_ids) > 1:
            raise ValueError("Existing demo alerts refer to different devices")
        if device_ids:
            device_id = device_ids.pop()
            if session.get(DeviceRow, device_id) is None:
                raise ValueError(f"Demo alert device {device_id} no longer exists")
        else:
            device_id = session.scalar(
                select(DeviceRow.device_id)
                .where(~exists().where(AlertRow.device_id == DeviceRow.device_id))
                .order_by(DeviceRow.device_id)
                .limit(1)
            )
            if device_id is None:
                device_id = session.scalar(
                    select(DeviceRow.device_id).order_by(DeviceRow.device_id).limit(1)
                )
            if device_id is None:
                raise ValueError("At least one existing device is required to seed demo alerts")

        now = datetime.now(timezone.utc)
        for index, (alert_id, message) in enumerate(DEMO_ALERTS):
            if alert_id not in existing:
                session.add(AlertRow(
                    id=alert_id,
                    device_id=device_id,
                    message=message,
                    severity="warning",
                    timestamp=now - timedelta(minutes=len(DEMO_ALERTS) - index - 1),
                ))
        return len(DEMO_ALERTS) - len(existing), len(existing)


def cleanup_demo_alerts() -> int:
    with SessionLocal.begin() as session:
        deleted = 0
        for alert_id, message in DEMO_ALERTS:
            result = session.execute(
                delete(AlertRow).where(
                    AlertRow.id == alert_id, AlertRow.message == message
                )
            )
            deleted += result.rowcount
        return deleted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cleanup", action="store_true", help="remove only these demo alerts")
    args = parser.parse_args()
    if engine.url.database is None or not Path(engine.url.database).is_file():
        raise FileNotFoundError("Configured SQLite database does not exist")
    if args.cleanup:
        print(f"Removed demo alerts: {cleanup_demo_alerts()}")
    else:
        inserted, skipped = seed_demo_alerts()
        print(f"Inserted: {inserted}; skipped: {skipped}")
        print("Demo alert IDs:", ", ".join(alert_id for alert_id, _ in DEMO_ALERTS))


if __name__ == "__main__":
    main()
