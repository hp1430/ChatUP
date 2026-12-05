from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from chatup.agents.utlis import _content


def _emit(event: dict[str, Any]) -> str:
    """Format an event dictionary as a frontend-compatible SSE frame."""
    return f"data: {json.dumps(event)}\n\n"


def _args_summary(args: Any, max_len: int = 200) -> str | None:
    """Serialize tool call arguments into a truncated summary string."""
    if not args:
        return None
    try:
        summary = json.dumps(args)
    except TypeError:
        summary = str(args)
    return summary[:max_len]


def iter_chat_sse_events(
    agent: CompiledStateGraph,
    user_message: str,
    config: RunnableConfig | None,
    thread_id: str,
) -> Iterator[str]:
    """Stream AI tokens, tool calls, and tool messages as frontend-compatible SSE frames."""
    yield _emit({"type": "start"})

    reply_parts: list[str] = []
    token_started = False
    seen_tool_call_ids: set[str] = set()

    try:
        for chunk, _metadata in agent.stream(
            {"messages": [{"role": "user", "content": user_message}]},
            config=config,
            stream_mode="messages",
        ):
            if isinstance(chunk, (AIMessage, AIMessageChunk)) and chunk.tool_calls:
                for tc in chunk.tool_calls:
                    tc_id = tc.get("id")
                    name = tc.get("name")
                    if not name or (tc_id and tc_id in seen_tool_call_ids):
                        continue
                    if tc_id:
                        seen_tool_call_ids.add(tc_id)
                    args_summary = _args_summary(tc.get("args"))
                    event: dict[str, Any] = {"type": "tool_call", "name": name}
                    if args_summary:
                        event["args_summary"] = args_summary
                    yield _emit(event)
            elif isinstance(chunk, ToolMessage):
                preview = _content(chunk)[:200]
                event = {"type": "tool_result", "name": chunk.name or "tool"}
                if preview:
                    event["preview"] = preview
                yield _emit(event)
            elif isinstance(chunk, AIMessageChunk):
                text = _content(chunk)
                if not text:
                    continue
                if not token_started:
                    yield _emit({"type": "token_start"})
                    token_started = True
                reply_parts.append(text)
                yield _emit({"type": "token", "content": text})

        yield _emit(
            {
                "type": "done",
                "reply": "".join(reply_parts),
                "thread_id": thread_id,
            }
        )
    except Exception as exc:
        yield _emit({"type": "error", "message": str(exc)})
