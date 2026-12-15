"""Health probes. Unauthenticated and free of internal details."""

from typing import Literal

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text

from kaghaz.http.deps import ResourcesDep

router = APIRouter(tags=["health"])


class HealthRead(BaseModel):
    """Probe response."""

    status: Literal["ok", "unavailable"]


@router.get("/healthz", response_model=HealthRead, summary="Liveness probe")
async def healthz() -> HealthRead:
    """The process is up. Touches no dependencies."""
    return HealthRead(status="ok")


@router.get(
    "/readyz",
    response_model=HealthRead,
    summary="Readiness probe",
    responses={503: {"model": HealthRead}},
)
async def readyz(resources: ResourcesDep) -> HealthRead | JSONResponse:
    """Database and Redis reachable."""
    try:
        async with resources.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await resources.redis.ping()
    except Exception:  # noqa: BLE001  # reason: any dependency failure means not ready
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"status": "unavailable"}
        )
    return HealthRead(status="ok")
