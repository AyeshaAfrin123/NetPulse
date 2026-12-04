from fastapi import APIRouter

from app.container import AnalyticsRepositoryDependency
from app.models import DeviceAnalytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/devices", response_model=DeviceAnalytics)
def device_analytics(repository: AnalyticsRepositoryDependency) -> DeviceAnalytics:
    return repository.device_analytics()
