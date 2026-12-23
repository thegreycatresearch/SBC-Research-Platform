"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import sbc
import sbc.db  # registers audit listeners
from sbc.api.errors import register_exception_handlers
from sbc.api.middleware import RequestContextMiddleware
from sbc.api.v1 import router as v1_router
from sbc.core.config import Settings, get_settings
from sbc.core.logging import configure_logging, get_logger
from sbc.db.session import Database

log = get_logger("sbc.app")

DESCRIPTION = """
**SBC Research Platform** - Borneo Bay Cat Biodiversity & Genomics Information System.

An independent scientific information platform, initially focused on
*Catopuma badia* (Bornean bay cat) and Bornean biodiversity. Every record
carries provenance (data source, import batch, raw payload) and a full audit
trail. Sensitive wildlife coordinates are generalized or withheld by default.
"""


def create_app(settings: Settings | None = None, database: Database | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.database = database or Database(settings)
        log.info("startup", environment=settings.environment.value, version=sbc.__version__)
        try:
            yield
        finally:
            if database is None:
                await app.state.database.dispose()
            log.info("shutdown")

    app = FastAPI(
        title=settings.app_name,
        version=sbc.__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        debug=settings.debug,
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID"],
        )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(v1_router, prefix=settings.api_prefix)

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": sbc.__version__,
            "docs": "/docs",
            "api": settings.api_prefix,
        }

    return app


app = create_app()
