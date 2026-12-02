from fastapi import APIRouter

from app import __version__
from app.models.common import HealthStatus
from app.services.llm import ai_enabled

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    return HealthStatus(status="ok", version=__version__, ai=ai_enabled())
