"""Append-only project event log used by the API and pipeline progress UI."""

from __future__ import annotations

import contextvars
from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from gamefactory.api.store import Store

_store: Optional["Store"] = None
CURRENT_PROJECT: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("current_project", default=None)

EVENT_TYPES = (
    "project.created",
    "project.updated",
    "status",
    "plan.created",
    "todo.updated",
    "node.started",
    "node.finished",
    "tool.started",
    "tool.finished",
    "message",
    "question.asked",
    "question.answered",
    "screenshot",
    "device.step",
    "build.progress",
    "result.ready",
    "error",
)


def sync_project_title(title: str) -> None:
    """Persist the game title on the active project and notify the web UI."""
    cleaned = (title or "").strip()
    if not cleaned:
        return
    target = CURRENT_PROJECT.get()
    if not target:
        return
    store().update_project(target, title=cleaned)
    emit("project.updated", {"title": cleaned}, key=f"title:{cleaned}")


def store() -> "Store":
    global _store
    if _store is None:
        from gamefactory.api.store import Store

        _store = Store()
    return _store


def reset_store() -> None:
    global _store
    _store = None


def emit(
    type: str,
    payload: Optional[Dict[str, Any]] = None,
    key: Optional[str] = None,
    project_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Record a progress event for the active project. No-op when no project is bound (CLI runs)."""
    target = project_id or CURRENT_PROJECT.get()
    if not target:
        return None
    return store().append_event(target, type, payload or {}, key)


def bind_project(project_id: Optional[str]) -> contextvars.Token:
    return CURRENT_PROJECT.set(project_id)
