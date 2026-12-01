from __future__ import annotations
import json
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage


def _content(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return str(content)

def messages_to_openai_dicts(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    """Convert LangChain BaseMessage objects into OpenAI-compatible [{role, content}] dicts."""

    output: list[dict[str, Any]] = []

    for message in messages:
        if isinstance(message, HumanMessage):
            role = "user"
        elif isinstance(message, AIMessage):
            role = "assistant"
        elif isinstance(message, SystemMessage):
            role = "system"
        elif isinstance(message, ToolMessage):
            role = "tool"
        else:
            raise ValueError(f"Unsupported message type: {type(message)}")

        content = _content(message)
        if not content:
            continue

        if isinstance(message, ToolMessage):
            output.append({"role": "tool", "content": content, "tool_call_id": message.tool_call_id})
        else:
            output.append({"role": role, "content": content})


def extract_assistant_reply(messages: list[BaseMessage]) -> str:
    """Last non-empty assistant text (skips tool-call-only turns)."""
    for message in reversed(messages):
        if not isinstance(message, AIMessage):
            continue
        text = _content(message).strip()
        if text:
            return text
    return ""


def checkpoint_messages_to_chat(messages: list[BaseMessage]) -> list[dict[str, str]]:
    """Convert checkpointed BaseMessage objects into [{role, content}] dicts."""
    result: list[dict[str, str]] = []
    for message in messages:
        if isinstance(message, HumanMessage):
            role = "user"
        elif isinstance(message, AIMessage):
            role = "assistant"
        else:
            continue
        text = _content(message).strip()
        if text:
            result.append({"role": role, "content": text})
    return result