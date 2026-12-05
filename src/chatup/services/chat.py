from collections.abc import AsyncIterator

from psycopg_pool import AsyncConnectionPool

from chatup.agents.runtime import AppRuntime
from chatup.agents.streaming import iter_chat_sse_events
from chatup.repositories import touch_thread
from chatup.services.threads import verify_thread_ownership


async def chat_once(
    pool: AsyncConnectionPool,
    runtime: AppRuntime,
    thread_id: str,
    user_id: str,
    message: str,
) -> dict[str, str]:
    """Send a single message in a thread using the LangGraph checkpointer runtime."""
    if not await verify_thread_ownership(pool, thread_id=thread_id, user_id=user_id):
        raise PermissionError("Thread does not belong to user")

    reply, _ = runtime.chat(
        user_id=user_id,
        thread_id=thread_id,
        user_message=message,
    )
    await touch_thread(pool, thread_id=thread_id)
    return {"reply": reply, "thread_id": thread_id}


async def get_thread_messages(
    pool: AsyncConnectionPool,
    runtime: AppRuntime,
    thread_id: str,
    user_id: str,
) -> list[dict[str, str]]:
    """Return the serialized chat history for a thread if it belongs to user_id."""
    if not await verify_thread_ownership(pool, thread_id=thread_id, user_id=user_id):
        raise PermissionError("Thread does not belong to user")

    return runtime.get_chat_history(user_id=user_id, thread_id=thread_id)


async def get_thread_compaction(
    pool: AsyncConnectionPool,
    runtime: AppRuntime,
    thread_id: str,
    user_id: str,
) -> dict[str, str | bool | None]:
    """Return the latest compaction summary for a thread if it belongs to user_id."""
    if not await verify_thread_ownership(pool, thread_id=thread_id, user_id=user_id):
        raise PermissionError("Thread does not belong to user")

    summary = runtime.get_compaction_summary(user_id=user_id, thread_id=thread_id)
    return {
        "thread_id": thread_id,
        "has_compaction": bool(summary),
        "summary": summary or None,
    }


async def compact_thread_history(
    pool: AsyncConnectionPool,
    runtime: AppRuntime,
    thread_id: str,
    user_id: str,
) -> dict[str, object]:
    """Verify thread ownership, compact the thread checkpoint, and touch the thread."""
    if not await verify_thread_ownership(pool, thread_id=thread_id, user_id=user_id):
        raise PermissionError("Thread does not belong to user")

    result = runtime.compact_thread(user_id=user_id, thread_id=thread_id)
    await touch_thread(pool, thread_id=thread_id)
    return result


async def chat_stream(
    pool: AsyncConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> AsyncIterator[str]:
    """Stream SSE chat events for a thread and update long-term memory afterward."""
    if not await verify_thread_ownership(pool, thread_id=thread_id, user_id=user_id):
        raise PermissionError("Thread does not belong to user")

    config = runtime._chat_config(user_id, thread_id)
    try:
        for frame in iter_chat_sse_events(
            user_message=message,
            agent=runtime.agent,
            config=config,
            thread_id=thread_id,
        ):
            yield frame
    finally:
        snapshot = runtime.agent.get_state(config)
        messages = (snapshot.values or {}).get("messages") or []
        runtime.memory.schedule_background(messages, config)
        await touch_thread(pool, thread_id=thread_id)
