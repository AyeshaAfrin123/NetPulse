"""Read-only SQLite-backed device analytics."""

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import AlertRow, DeviceRow
from app.models import (
    DeviceAlertCount, DeviceAnalytics, DeviceStatusCount, DeviceTypeCount,
    DeviceTypeStatusCount,
)
from app.repositories.sqlalchemy_device_repository import alert_from_row


class AnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def device_analytics(self) -> DeviceAnalytics:
        total, online, offline = self.session.execute(
            select(
                func.count(DeviceRow.device_id),
                func.count(DeviceRow.device_id).filter(DeviceRow.status == "online"),
                func.count(DeviceRow.device_id).filter(DeviceRow.status == "offline"),
            )
        ).one()
        by_type = self.session.execute(
            select(
                DeviceRow.device_type,
                func.count(DeviceRow.device_id),
                func.count(DeviceRow.device_id).filter(DeviceRow.status == "online"),
                func.count(DeviceRow.device_id).filter(DeviceRow.status == "offline"),
            )
            .group_by(DeviceRow.device_type)
            .order_by(DeviceRow.device_type)
        ).all()
        by_status = self.session.execute(
            select(DeviceRow.status, func.count(DeviceRow.device_id))
            .group_by(DeviceRow.status)
            .order_by(DeviceRow.status)
        )
        total_alerts = self.session.scalar(select(func.count(AlertRow.id)))
        if total_alerts is None:
            raise RuntimeError("Unable to count alerts")

        alert_count = func.count(AlertRow.id)
        per_device = self.session.execute(
            select(DeviceRow.device_id, DeviceRow.name, alert_count)
            .outerjoin(AlertRow, DeviceRow.device_id == AlertRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .order_by(DeviceRow.device_id)
        )
        repeated = self.session.execute(
            select(DeviceRow.device_id, DeviceRow.name, alert_count)
            .join(AlertRow, DeviceRow.device_id == AlertRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .having(alert_count > 1)
            .order_by(alert_count.desc(), DeviceRow.device_id)
        )

        newer = aliased(AlertRow)
        has_newer = exists(
            select(1).where(
                and_(
                    newer.device_id == AlertRow.device_id,
                    or_(
                        newer.timestamp > AlertRow.timestamp,
                        and_(
                            newer.timestamp == AlertRow.timestamp,
                            newer.id > AlertRow.id,
                        ),
                    ),
                )
            )
        )
        latest_id = (
            select(AlertRow.id)
            .where(AlertRow.device_id == DeviceRow.device_id, ~has_newer)
            .correlate(DeviceRow)
            .scalar_subquery()
        )
        latest = self.session.scalars(
            select(AlertRow)
            .join(DeviceRow, AlertRow.id == latest_id)
            .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
        )

        return DeviceAnalytics(
            total_devices=total,
            online_count=online,
            offline_count=offline,
            counts_by_device_type=[
                DeviceTypeCount(device_type=device_type, count=count)
                for device_type, count, _, _ in by_type
            ],
            counts_by_status=[
                DeviceStatusCount(status=status, count=count)
                for status, count in by_status
            ],
            counts_by_type_and_status=[
                DeviceTypeStatusCount(
                    device_type=device_type, online_count=online_count,
                    offline_count=offline_count,
                )
                for device_type, _, online_count, offline_count in by_type
            ],
            total_alerts=total_alerts,
            alerts_per_device=[
                DeviceAlertCount(device_id=device_id, name=name, alert_count=count)
                for device_id, name, count in per_device
            ],
            repeated_alert_devices=[
                DeviceAlertCount(device_id=device_id, name=name, alert_count=count)
                for device_id, name, count in repeated
            ],
            latest_alerts=[alert_from_row(row) for row in latest],
        )
