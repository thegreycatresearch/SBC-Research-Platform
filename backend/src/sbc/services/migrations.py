"""Report the state of database migrations (used by the readiness probe)."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

BACKEND_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_INI = BACKEND_ROOT / "alembic.ini"


def expected_head_revision() -> str | None:
    if not ALEMBIC_INI.exists():
        return None
    config = Config(str(ALEMBIC_INI))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    return heads[0] if len(heads) == 1 else ",".join(sorted(heads))


async def current_revision(engine: AsyncEngine) -> str | None:
    async with engine.connect() as conn:
        exists = (
            await conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL"))
        ).scalar_one()
        if not exists:
            return None
        return (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()


async def migration_status(engine: AsyncEngine) -> dict[str, str | bool | None]:
    expected = expected_head_revision()
    current = await current_revision(engine)
    return {
        "current": current,
        "expected": expected,
        "up_to_date": expected is not None and current == expected,
    }
