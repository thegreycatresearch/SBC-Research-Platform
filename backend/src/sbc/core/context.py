"""Per-request execution context propagated via ``contextvars``.

The HTTP middleware sets ``request_id`` and (once authentication exists)
``actor``; the audit listener reads them so every database change can be
traced to the request and principal that caused it. Works unchanged for
background jobs, which bind their own values.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("sbc_request_id", default=None)
_actor: ContextVar[str | None] = ContextVar("sbc_actor", default=None)
_change_reason: ContextVar[str | None] = ContextVar("sbc_change_reason", default=None)


def new_request_id() -> str:
    return uuid.uuid4().hex


def get_request_id() -> str | None:
    return _request_id.get()


def get_actor() -> str | None:
    return _actor.get()


def get_change_reason() -> str | None:
    return _change_reason.get()


@contextmanager
def request_context(
    request_id: str | None = None,
    actor: str | None = None,
    change_reason: str | None = None,
) -> Iterator[str]:
    rid = request_id or new_request_id()
    tokens = (
        _request_id.set(rid),
        _actor.set(actor),
        _change_reason.set(change_reason),
    )
    try:
        yield rid
    finally:
        _request_id.reset(tokens[0])
        _actor.reset(tokens[1])
        _change_reason.reset(tokens[2])
