from __future__ import annotations

from typing import cast

from e2b_code_interpreter import Sandbox
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from chatup.agents.sandbox_store import get_sandbox_id, set_sandbox_id
from chatup.config.settings import get_settings

_MAX_OUTPUT_CHARS = 8000


def _truncate(text: str, limit: int = _MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated {len(text) - limit} chars]"


def _get_or_create_sandbox(thread_id: str, api_key: str, timeout: int) -> Sandbox:
    """Reconnect to an existing thread sandbox or create and store a new one."""
    existing_id = get_sandbox_id(thread_id)
    if existing_id:
        try:
            return cast(Sandbox, Sandbox.connect(existing_id, api_key=api_key))
        except Exception:
            pass

    sandbox = Sandbox.create(api_key=api_key, timeout=timeout)
    set_sandbox_id(thread_id, sandbox.sandbox_id)
    return sandbox


@tool
def execute_code_in_sandbox(code: str, config: RunnableConfig) -> str:
    """Execute code in a persistent per-thread E2B sandbox and return the output.

    Use this tool for any coding, calculation, data processing, or verification task.
    Variables, imports, and files persist across calls within the same thread.
    """
    settings = get_settings()
    if not settings.e2b_enabled or not settings.e2b_api_key:
        return "E2B sandbox execution is disabled or E2B_API_KEY is not configured."

    thread_id = str(config.get("configurable", {}).get("thread_id") or "default")
    sandbox = _get_or_create_sandbox(
        thread_id=thread_id,
        api_key=settings.e2b_api_key,
        timeout=settings.e2b_timeout_seconds,
    )

    execution = sandbox.run_code(code)

    parts: list[str] = []
    if execution.logs.stdout:
        parts.append("stdout:\n" + "".join(execution.logs.stdout).strip())
    if execution.logs.stderr:
        parts.append("stderr:\n" + "".join(execution.logs.stderr).strip())
    if execution.results:
        rendered = [str(r.text if hasattr(r, "text") and r.text is not None else r) for r in execution.results]
        parts.append("results:\n" + "\n".join(rendered))
    if execution.error:
        parts.append(
            f"error:\n{execution.error.name}: {execution.error.value}\n{execution.error.traceback}"
        )

    output = "\n\n".join(parts) if parts else "(no output)"
    return _truncate(output)
