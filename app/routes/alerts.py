from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.container import DeviceServiceDependency
from app.models import AlertResponse

router = APIRouter(tags=["alerts"], dependencies=[Depends(get_current_user)])


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(device_service: DeviceServiceDependency) -> list[AlertResponse]:
    return device_service.list_alerts()
