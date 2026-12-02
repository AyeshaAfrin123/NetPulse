from fastapi import APIRouter, HTTPException

from app.container import device_service
from app.models import DeviceCreate, DeviceResponse, StatusUpdate
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError

router = APIRouter(prefix="/devices", tags=["devices"])


@router.get("", response_model=list[DeviceResponse])
def list_devices() -> list[DeviceResponse]:
    return device_service.list()


@router.post(
    "",
    response_model=DeviceResponse,
    status_code=201,
    responses={409: {"description": "Device ID already exists"}},
)
def create_device(payload: DeviceCreate) -> DeviceResponse:
    try:
        return device_service.register(payload)
    except DeviceAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get(
    "/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(device_id: str) -> DeviceResponse:
    try:
        return device_service.get(device_id)
    except DeviceNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.patch(
    "/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device_status(device_id: str, payload: StatusUpdate) -> DeviceResponse:
    try:
        return device_service.update_status(device_id, payload.status)
    except DeviceNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
