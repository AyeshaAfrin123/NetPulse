"""Shared application service instances."""

from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import DeviceService

device_repository = InMemoryDeviceRepository()
device_service = DeviceService(device_repository)
