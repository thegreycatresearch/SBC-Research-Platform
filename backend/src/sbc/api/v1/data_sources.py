"""Data source registry endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status

from sbc.api.deps import PaginationDep, SessionDep
from sbc.api.schemas import DataSourceCreate, DataSourceRead, DataSourceUpdate, Page
from sbc.models.enums import DataSourceType
from sbc.services import data_sources as svc

router = APIRouter(prefix="/data-sources", tags=["provenance"])


@router.get("", response_model=Page[DataSourceRead], summary="List registered data sources")
async def list_data_sources(
    session: SessionDep,
    page: PaginationDep,
    source_type: Annotated[DataSourceType | None, Query()] = None,
    active_only: Annotated[bool, Query()] = False,
) -> Page[DataSourceRead]:
    items, total = await svc.list_data_sources(
        session,
        limit=page.limit,
        offset=page.offset,
        source_type=source_type.value if source_type else None,
        active_only=active_only,
    )
    return Page(
        items=[DataSourceRead.model_validate(i) for i in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/{key}",
    response_model=DataSourceRead,
    summary="Get a data source by UUID, accession or code",
)
async def get_data_source(key: str, session: SessionDep) -> DataSourceRead:
    return DataSourceRead.model_validate(await svc.get_data_source(session, key))


@router.post(
    "",
    response_model=DataSourceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a data source",
)
async def create_data_source(payload: DataSourceCreate, session: SessionDep) -> DataSourceRead:
    return DataSourceRead.model_validate(await svc.create_data_source(session, payload))


@router.patch("/{key}", response_model=DataSourceRead, summary="Update a data source")
async def update_data_source(
    key: str, payload: DataSourceUpdate, session: SessionDep
) -> DataSourceRead:
    return DataSourceRead.model_validate(await svc.update_data_source(session, key, payload))
