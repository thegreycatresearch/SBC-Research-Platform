"""HTTP middleware: request id + context binding + access log."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from structlog.contextvars import bind_contextvars, clear_contextvars

from sbc.core import context
from sbc.core.logging import get_logger

REQUEST_ID_HEADER = "X-Request-ID"

log = get_logger("sbc.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get(REQUEST_ID_HEADER)
        request_id = incoming if incoming and len(incoming) <= 64 else context.new_request_id()
        started = time.perf_counter()
        clear_contextvars()
        bind_contextvars(request_id=request_id, path=request.url.path, method=request.method)
        with context.request_context(request_id=request_id):
            try:
                response = await call_next(request)
            except Exception:
                log.exception("request_failed")
                raise
            finally:
                clear_contextvars()
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers[REQUEST_ID_HEADER] = request_id
        log.info(
            "request",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
        )
        return response
