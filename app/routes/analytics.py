from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.container import AnalyticsRepositoryDependency
from app.models import DeviceAnalytics

router = APIRouter(
    prefix="/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)]
)


@router.get("/devices", response_model=DeviceAnalytics)
def device_analytics(repository: AnalyticsRepositoryDependency) -> DeviceAnalytics:
    return repository.device_analytics()
