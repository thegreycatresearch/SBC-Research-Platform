"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

import sbc
from sbc.api.deps import DatabaseDep, SettingsDep
from sbc.api.schemas import HealthStatus, ReadinessStatus
from sbc.core.exceptions import DatabaseUnavailableError
from sbc.services.migrations import migration_status

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus, summary="Liveness probe")
async def health(settings: SettingsDep) -> HealthStatus:
    return HealthStatus(
        status="ok",
        service=settings.app_name,
        version=sbc.__version__,
        environment=settings.environment.value,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessStatus,
    summary="Readiness probe (database + migrations)",
    responses={503: {"description": "Database unreachable or migrations pending"}},
)
async def ready(
    settings: SettingsDep, database: DatabaseDep, response: Response
) -> ReadinessStatus:
    try:
        db_info = await database.ping()
    except DatabaseUnavailableError as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessStatus(
            status="unavailable",
            service=settings.app_name,
            version=sbc.__version__,
            environment=settings.environment.value,
            database={"error": exc.detail},
            migrations={"current": None, "expected": None, "up_to_date": False},
        )
    migrations = await migration_status(database.engine)
    ok = bool(migrations["up_to_date"]) and db_info.get("postgis") not in (None, "missing")
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessStatus(
        status="ready" if ok else "degraded",
        service=settings.app_name,
        version=sbc.__version__,
        environment=settings.environment.value,
        database=db_info,
        migrations=migrations,
    )
