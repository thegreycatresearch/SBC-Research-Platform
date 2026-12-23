"""API v1 router aggregation."""

from fastapi import APIRouter

from sbc.api.v1 import data_sources, health, provenance

router = APIRouter()
router.include_router(health.router)
router.include_router(data_sources.router)
router.include_router(provenance.router)

__all__ = ["router"]
