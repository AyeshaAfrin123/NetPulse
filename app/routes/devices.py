from typing import Literal

import structlog
from fastapi import APIRouter, Depends, Query

from app.auth import get_current_user, require_admin
from app.container import DeviceServiceDependency
from app.models import DeviceCreate, DeviceResponse, DeviceSummary, StatusUpdate
from app.services.probe import simulate_device_probe

router = APIRouter(
    prefix="/devices", tags=["devices"], dependencies=[Depends(get_current_user)]
)
DEFAULT_PAGE_SIZE = 20
logger = structlog.get_logger(__name__)


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    device_service: DeviceServiceDependency,
    status: Literal["online", "offline"] | None = None,
    device_type: Literal["router", "switch", "server"] | None = None,
    search: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
) -> list[DeviceResponse]:
    page_limit = limit
    if page_limit is None and offset is not None:
        page_limit = DEFAULT_PAGE_SIZE
    return device_service.list(
        status=status,
        device_type=device_type,
        search=search,
        limit=page_limit,
        offset=offset or 0,
    )


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=201,
    responses={409: {"description": "Device ID already exists"}},
    dependencies=[Depends(require_admin)],
)
def create_device(
    payload: DeviceCreate, device_service: DeviceServiceDependency
) -> DeviceResponse:
    logger.info("device_registration_requested", device_id=payload.device_id)
    return device_service.register(payload)


@router.get("/summary", response_model=DeviceSummary)
def get_device_summary(device_service: DeviceServiceDependency) -> DeviceSummary:
    return device_service.get_device_summary()


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(device_id: str, device_service: DeviceServiceDependency) -> DeviceResponse:
    return device_service.get(device_id)


@router.get(
    "/{device_id}/probe",
    responses={404: {"description": "Device not found"}},
)
async def probe_device(
    device_id: str, device_service: DeviceServiceDependency
) -> dict[str, str | bool]:
    device_service.get(device_id)
    return await simulate_device_probe(device_id)


@router.patch(
    "/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(require_admin)],
)
def update_device_status(
    device_id: str, payload: StatusUpdate, device_service: DeviceServiceDependency
) -> DeviceResponse:
    return device_service.update_status(device_id, payload.status)
