"""SQLAlchemy mappings matching the existing API fields."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class DeviceRow(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(
            "(device_type IS NULL AND ip_address IS NULL AND status IS NULL) OR "
            "(device_type IS NOT NULL AND ip_address IS NOT NULL AND status IS NOT NULL)",
            name="complete_or_legacy_device",
        ),
    )

    device_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    device_type: Mapped[str | None]
    ip_address: Mapped[str | None]
    status: Mapped[str | None]


class AlertRow(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(primary_key=True)
    device_id: Mapped[str]
    message: Mapped[str]
    severity: Mapped[str]
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
