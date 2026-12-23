"""Automatic audit trail and version history for audited models.

Any mapped class with ``__sbc_audited__ = True`` (all ``ScientificRecordMixin``
models) gets, on every flush:

* an ``audit.audit_log`` row per insert / update / delete, with a column-level
  diff and the current request id / actor;
* on update and delete, an ``audit.record_versions`` row holding the *previous*
  state of the record, and ``version`` incremented on update.

Version 1 of a record is the live row itself; ``record_versions`` therefore
contains exactly the superseded states, so the full history of a record is
``record_versions`` + the current row.
"""

from __future__ import annotations

import datetime as dt
import decimal
import enum
import uuid
from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from sbc.core import context
from sbc.models.audit import AuditLog, RecordVersion
from sbc.models.enums import AuditAction

_REGISTERED = False


def is_audited(obj: object) -> bool:
    return bool(getattr(type(obj), "__sbc_audited__", False)) and not isinstance(
        obj, AuditLog | RecordVersion
    )


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [_jsonable(v) for v in value]
    # GeoAlchemy2 WKBElement / WKTElement and anything else: best-effort text form.
    desc = getattr(value, "desc", None)
    if isinstance(desc, str):
        return desc
    to_shape = getattr(value, "__geo_interface__", None)
    if to_shape is not None:
        return to_shape
    return str(value)


def _previous_value(obj: object, key: str) -> Any:
    """Value of ``key`` as last loaded from the database.

    SQLAlchemy reports the prior value in ``history.deleted`` when it was
    loaded. If the attribute was never populated (e.g. not set on insert) the
    database held NULL, so the prior value is ``None``.
    """
    hist = inspect(obj).attrs[key].history
    if hist.deleted:
        return hist.deleted[0]
    if hist.added:
        return None
    return getattr(obj, key)


def snapshot(obj: object, *, previous: bool = True) -> dict[str, Any]:
    """Column values of ``obj`` as a JSON-safe dict.

    ``previous=True`` (default) returns the values as last persisted, i.e. the
    state being superseded; ``previous=False`` returns the in-memory values.
    """
    state = inspect(obj)
    if previous:
        return {
            attr.key: _jsonable(_previous_value(obj, attr.key))
            for attr in state.mapper.column_attrs
        }
    return {attr.key: _jsonable(getattr(obj, attr.key)) for attr in state.mapper.column_attrs}


def diff(obj: object) -> dict[str, dict[str, Any]]:
    state = inspect(obj)
    changes: dict[str, dict[str, Any]] = {}
    for attr in state.mapper.column_attrs:
        hist = state.attrs[attr.key].history
        if not hist.has_changes():
            continue
        old = _previous_value(obj, attr.key)
        new = hist.added[0] if hist.added else None
        if _jsonable(old) == _jsonable(new):
            continue
        changes[attr.key] = {"old": _jsonable(old), "new": _jsonable(new)}
    return changes


def _table_name(obj: object) -> str:
    table = inspect(obj).mapper.local_table
    return f"{table.schema}.{table.name}" if table.schema else table.name


def _before_flush(session: Session, flush_context: Any, instances: Any) -> None:
    request_id = context.get_request_id()
    actor = context.get_actor()
    reason = context.get_change_reason()
    now = dt.datetime.now(dt.UTC)

    for obj in list(session.new):
        if not is_audited(obj):
            continue
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()  # type: ignore[attr-defined]
        session.add(
            AuditLog(
                entity_table=_table_name(obj),
                entity_id=obj.id,  # type: ignore[attr-defined]
                action=AuditAction.INSERT,
                actor=actor,
                request_id=request_id,
                changes=snapshot(obj, previous=False),
                reason=reason,
            )
        )

    for obj in list(session.dirty):
        if not is_audited(obj) or not session.is_modified(obj):
            continue
        changes = diff(obj)
        if not changes:
            continue
        previous = snapshot(obj)
        current_version = int(getattr(obj, "version", 1) or 1)
        obj.version = current_version + 1  # type: ignore[attr-defined]
        changes["version"] = {"old": current_version, "new": current_version + 1}
        session.add(
            RecordVersion(
                entity_table=_table_name(obj),
                entity_id=obj.id,  # type: ignore[attr-defined]
                version=current_version,
                snapshot=previous,
                valid_from=_parse_ts(previous.get("updated_at")) or now,
                valid_to=now,
                actor=actor,
                request_id=request_id,
            )
        )
        session.add(
            AuditLog(
                entity_table=_table_name(obj),
                entity_id=obj.id,  # type: ignore[attr-defined]
                action=AuditAction.UPDATE,
                actor=actor,
                request_id=request_id,
                changes=changes,
                reason=reason,
            )
        )

    for obj in list(session.deleted):
        if not is_audited(obj):
            continue
        last = snapshot(obj)
        session.add(
            RecordVersion(
                entity_table=_table_name(obj),
                entity_id=obj.id,  # type: ignore[attr-defined]
                version=int(getattr(obj, "version", 1) or 1),
                snapshot=last,
                valid_from=_parse_ts(last.get("updated_at")) or now,
                valid_to=now,
                actor=actor,
                request_id=request_id,
            )
        )
        session.add(
            AuditLog(
                entity_table=_table_name(obj),
                entity_id=obj.id,  # type: ignore[attr-defined]
                action=AuditAction.DELETE,
                actor=actor,
                request_id=request_id,
                changes=last,
                reason=reason,
            )
        )


def _parse_ts(value: Any) -> dt.datetime | None:
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def register_audit_listeners() -> None:
    """Attach the flush listener to every ``Session`` (idempotent)."""
    global _REGISTERED
    if _REGISTERED:
        return
    event.listen(Session, "before_flush", _before_flush)
    _REGISTERED = True


__all__ = ["diff", "is_audited", "register_audit_listeners", "snapshot"]
