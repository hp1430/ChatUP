from __future__ import annotations

from threading import Lock

_SANDBOX_IDS_BY_THREAD: dict[str, str] = {}
_LOCK = Lock()


def get_sandbox_id(thread_id: str) -> str | None:
    """Return the active E2B sandbox_id for a thread, if any."""
    with _LOCK:
        return _SANDBOX_IDS_BY_THREAD.get(thread_id)


def set_sandbox_id(thread_id: str, sandbox_id: str) -> None:
    """Store or update the E2B sandbox_id for a thread."""
    with _LOCK:
        _SANDBOX_IDS_BY_THREAD[thread_id] = sandbox_id


def delete_sandbox_id(thread_id: str) -> str | None:
    """Remove and return the stored E2B sandbox_id for a thread, if present."""
    with _LOCK:
        return _SANDBOX_IDS_BY_THREAD.pop(thread_id, None)
