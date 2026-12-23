"""Pydantic response/request schemas for the initial API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from sbc.models.enums import AuditAction, DataSourceType, ImportStatus


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class Page[T](APIModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class ProblemDetail(BaseModel):
    """RFC 9457 problem details."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    request_id: str | None = None
    errors: list[dict[str, Any]] | None = None


# --- Health ----------------------------------------------------------------


class HealthStatus(BaseModel):
    status: str = Field(examples=["ok"])
    service: str
    version: str
    environment: str


class ReadinessStatus(HealthStatus):
    database: dict[str, str]
    migrations: dict[str, str | bool | None]


# --- Data sources ----------------------------------------------------------


class DataSourceCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_.-]{1,62}$")
    name: str = Field(min_length=1, max_length=255)
    source_type: DataSourceType
    description: str | None = None
    homepage_url: str | None = None
    api_url: str | None = None
    license: str | None = Field(default=None, max_length=128)
    citation: str | None = None
    contact: str | None = Field(default=None, max_length=255)
    extra: dict[str, Any] = Field(default_factory=dict)


class DataSourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    source_type: DataSourceType | None = None
    description: str | None = None
    homepage_url: str | None = None
    api_url: str | None = None
    license: str | None = Field(default=None, max_length=128)
    citation: str | None = None
    contact: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    extra: dict[str, Any] | None = None


class DataSourceRead(APIModel):
    id: uuid.UUID
    accession: str
    code: str
    name: str
    source_type: DataSourceType
    description: str | None
    homepage_url: str | None
    api_url: str | None
    license: str | None
    citation: str | None
    contact: str | None
    is_active: bool
    extra: dict[str, Any]
    created_at: datetime
    updated_at: datetime


# --- Import batches --------------------------------------------------------


class ImportBatchRead(APIModel):
    id: uuid.UUID
    data_source_id: uuid.UUID
    importer: str
    importer_version: str | None
    status: ImportStatus
    parameters: dict[str, Any]
    started_at: datetime | None
    finished_at: datetime | None
    record_count: int
    error_count: int
    source_snapshot_checksum: str | None
    initiated_by: str | None
    created_at: datetime


# --- Audit -----------------------------------------------------------------


class AuditLogRead(APIModel):
    id: uuid.UUID
    entity_table: str
    entity_id: uuid.UUID
    action: AuditAction
    occurred_at: datetime
    actor: str | None
    request_id: str | None
    changes: dict[str, Any]
    reason: str | None


class RecordVersionRead(APIModel):
    id: uuid.UUID
    entity_table: str
    entity_id: uuid.UUID
    version: int
    snapshot: dict[str, Any]
    valid_from: datetime
    valid_to: datetime | None
    actor: str | None


class ProvenanceRead(BaseModel):
    """Provenance summary for any scientific record."""

    entity_table: str
    entity_id: uuid.UUID
    data_source: DataSourceRead | None
    import_batch: ImportBatchRead | None
    source_record_id: str | None
    source_url: str | None
    retrieved_at: datetime | None
    license: str | None
    current_version: int
    history: list[RecordVersionRead]
    audit_trail: list[AuditLogRead]


# --- Coordinates -----------------------------------------------------------


class PublicCoordinatesRead(BaseModel):
    """Coordinates after the sensitivity policy has been applied."""

    latitude: float | None
    longitude: float | None
    coordinate_uncertainty_m: float | None
    is_generalized: bool
    is_withheld: bool
    sensitivity: str
