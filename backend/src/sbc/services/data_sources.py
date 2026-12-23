"""Data source registry service."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sbc.api.schemas import DataSourceCreate, DataSourceUpdate
from sbc.core.exceptions import ConflictError, NotFoundError
from sbc.models.core import DataSource


async def list_data_sources(
    session: AsyncSession,
    *,
    limit: int,
    offset: int,
    source_type: str | None = None,
    active_only: bool = False,
) -> tuple[list[DataSource], int]:
    stmt = select(DataSource)
    if source_type:
        stmt = stmt.where(DataSource.source_type == source_type)
    if active_only:
        stmt = stmt.where(DataSource.is_active.is_(True))
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (
        (await session.execute(stmt.order_by(DataSource.code).limit(limit).offset(offset)))
        .scalars()
        .all()
    )
    return list(rows), total


async def get_data_source(session: AsyncSession, key: uuid.UUID | str) -> DataSource:
    """Look up by UUID, accession or code."""
    if isinstance(key, uuid.UUID):
        stmt = select(DataSource).where(DataSource.id == key)
    else:
        try:
            stmt = select(DataSource).where(DataSource.id == uuid.UUID(key))
        except ValueError:
            stmt = select(DataSource).where(
                (DataSource.code == key.lower()) | (DataSource.accession == key.upper())
            )
    source = (await session.execute(stmt)).scalar_one_or_none()
    if source is None:
        raise NotFoundError("DataSource", key)
    return source


async def create_data_source(session: AsyncSession, payload: DataSourceCreate) -> DataSource:
    source = DataSource(**payload.model_dump())
    session.add(source)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError(f"A data source with code '{payload.code}' already exists") from exc
    return source


async def update_data_source(
    session: AsyncSession, key: uuid.UUID | str, payload: DataSourceUpdate
) -> DataSource:
    source = await get_data_source(session, key)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(source, field, value)
    await session.flush()
    return source


async def get_or_create_by_code(
    session: AsyncSession, payload: DataSourceCreate
) -> tuple[DataSource, bool]:
    existing = (
        await session.execute(select(DataSource).where(DataSource.code == payload.code))
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False
    return await create_data_source(session, payload), True
