from fastapi import APIRouter, Response

from app import __version__
from app.core.config import get_settings
from app.models.common import HealthStatus
from app.services.file_check import ACCEPTED
from app.services.llm import ai_enabled

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    settings = get_settings()
    return HealthStatus(
        status="ok",
        version=__version__,
        ai=ai_enabled(),
        max_upload_mb=settings.max_upload_mb,
        max_rows=settings.max_rows,
        max_excel_mb=settings.max_excel_mb,
        accepted=list(ACCEPTED),
    )


# Uptime checkers (UptimeRobot's free plan, for one) ask with HEAD, which wants no body.
@router.head("/health", include_in_schema=False)
def health_head() -> Response:
    return Response(status_code=200)
