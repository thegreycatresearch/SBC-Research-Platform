from __future__ import annotations

import pytest
from pydantic import ValidationError

from sbc.core.config import Environment, Settings


def test_defaults_are_development_and_psycopg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SBC_ENVIRONMENT", raising=False)
    s = Settings(_env_file=None)
    assert s.environment is Environment.DEVELOPMENT
    assert s.sqlalchemy_database_url.startswith("postgresql+psycopg://")


def test_plain_postgresql_scheme_is_normalized_to_psycopg() -> None:
    s = Settings(_env_file=None, database_url="postgresql://u:p@h:5432/db")
    assert s.sqlalchemy_database_url == "postgresql+psycopg://u:p@h:5432/db"


def test_test_database_url_defaults_to_suffix() -> None:
    s = Settings(_env_file=None, database_url="postgresql+psycopg://u:p@h:5432/sbc")
    assert s.sqlalchemy_test_database_url == "postgresql+psycopg://u:p@h:5432/sbc_test"


def test_explicit_test_database_url_wins() -> None:
    s = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://u:p@h:5432/sbc",
        test_database_url="postgresql+psycopg://u:p@other:5432/x",
    )
    assert s.sqlalchemy_test_database_url == "postgresql+psycopg://u:p@other:5432/x"


def test_other_drivers_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql+asyncpg://u:p@h/db")


def test_sensitive_grid_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, sensitive_coordinate_grid_degrees=0)
