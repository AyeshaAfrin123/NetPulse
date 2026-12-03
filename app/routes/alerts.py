from fastapi import APIRouter

from app.container import DeviceServiceDependency
from app.models import AlertResponse

router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(device_service: DeviceServiceDependency) -> list[AlertResponse]:
    return device_service.list_alerts()
