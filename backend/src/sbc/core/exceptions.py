"""Application exception hierarchy.

Service-layer code raises these exceptions; the API layer translates them into
RFC 9457 ``application/problem+json`` responses (see ``sbc.api.errors``).
"""

from __future__ import annotations

from typing import Any


class SBCError(Exception):
    """Base class for all domain errors."""

    status_code: int = 500
    title: str = "Internal Server Error"
    error_type: str = "about:blank"

    def __init__(self, detail: str | None = None, **extra: Any) -> None:
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.extra = extra

    def to_problem(self) -> dict[str, Any]:
        problem: dict[str, Any] = {
            "type": self.error_type,
            "title": self.title,
            "status": self.status_code,
            "detail": self.detail,
        }
        problem.update(self.extra)
        return problem


class NotFoundError(SBCError):
    status_code = 404
    title = "Not Found"
    error_type = "https://sbc.research/errors/not-found"

    def __init__(self, entity: str, identifier: Any) -> None:
        super().__init__(f"{entity} '{identifier}' was not found", entity=entity)
        self.entity = entity
        self.identifier = identifier


class ConflictError(SBCError):
    status_code = 409
    title = "Conflict"
    error_type = "https://sbc.research/errors/conflict"


class ValidationError(SBCError):
    status_code = 422
    title = "Validation Error"
    error_type = "https://sbc.research/errors/validation"


class PermissionDeniedError(SBCError):
    status_code = 403
    title = "Forbidden"
    error_type = "https://sbc.research/errors/forbidden"


class ProvenanceError(ValidationError):
    """Raised when a scientific record would be created without provenance."""

    title = "Missing Provenance"
    error_type = "https://sbc.research/errors/missing-provenance"


class DatabaseUnavailableError(SBCError):
    status_code = 503
    title = "Database Unavailable"
    error_type = "https://sbc.research/errors/database-unavailable"
