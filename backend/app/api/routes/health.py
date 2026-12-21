from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/")
def root_info(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    return {
        "service": "smiley-api",
        "status": "ok",
        "environment": settings.environment,
        "health": "/health",
        "docs": "/docs",
    }


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="smiley-api",
        environment=settings.environment,
    )
