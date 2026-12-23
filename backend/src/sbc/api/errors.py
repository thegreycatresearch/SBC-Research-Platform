"""Translate exceptions into RFC 9457 ``application/problem+json`` responses."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from sbc.core import context
from sbc.core.exceptions import SBCError
from sbc.core.logging import get_logger

log = get_logger("sbc.errors")

PROBLEM_MEDIA_TYPE = "application/problem+json"


def _problem_response(request: Request, status_code: int, body: dict) -> JSONResponse:
    body.setdefault("instance", str(request.url.path))
    body.setdefault("request_id", context.get_request_id())
    return JSONResponse(status_code=status_code, content=body, media_type=PROBLEM_MEDIA_TYPE)


async def sbc_error_handler(request: Request, exc: SBCError) -> JSONResponse:
    if exc.status_code >= 500:
        log.error("domain_error", error=type(exc).__name__, detail=exc.detail)
    return _problem_response(request, exc.status_code, exc.to_problem())


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _problem_response(
        request,
        exc.status_code,
        {
            "type": "about:blank",
            "title": exc.detail if isinstance(exc.detail, str) else "HTTP Error",
            "status": exc.status_code,
            "detail": exc.detail if isinstance(exc.detail, str) else None,
        },
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _problem_response(
        request,
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        {
            "type": "https://sbc.research/errors/validation",
            "title": "Validation Error",
            "status": status.HTTP_422_UNPROCESSABLE_CONTENT,
            "detail": "Request validation failed",
            "errors": [
                {"loc": list(e.get("loc", ())), "msg": e.get("msg"), "type": e.get("type")}
                for e in exc.errors()
            ],
        },
    )


async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # Constraint name is the most useful, non-sensitive part of the message.
    diag = getattr(exc.orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    detail = (
        f"Database constraint '{constraint}' violated"
        if constraint
        else "Database integrity constraint violated"
    )
    log.warning("integrity_error", constraint=constraint)
    return _problem_response(
        request,
        status.HTTP_409_CONFLICT,
        {
            "type": "https://sbc.research/errors/conflict",
            "title": "Conflict",
            "status": status.HTTP_409_CONFLICT,
            "detail": detail,
            "constraint": constraint,
        },
    )


async def operational_error_handler(request: Request, exc: OperationalError) -> JSONResponse:
    log.error("database_unavailable", error=str(exc.orig) if exc.orig else str(exc))
    return _problem_response(
        request,
        status.HTTP_503_SERVICE_UNAVAILABLE,
        {
            "type": "https://sbc.research/errors/database-unavailable",
            "title": "Database Unavailable",
            "status": status.HTTP_503_SERVICE_UNAVAILABLE,
            "detail": "The database could not be reached",
        },
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled_error")
    return _problem_response(
        request,
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        {
            "type": "about:blank",
            "title": "Internal Server Error",
            "status": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "detail": "An unexpected error occurred",
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(SBCError, sbc_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(IntegrityError, integrity_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(OperationalError, operational_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)
