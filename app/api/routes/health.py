from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    summary="Check service health",
    description="Returns `ok` while the service is running.",
)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")
