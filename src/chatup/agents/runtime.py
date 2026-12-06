from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
import os
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.postgres import PostgresStore

from chatup.agents.build import build_agent, build_summarization_middleware
from chatup.agents.e2b_decision import decide_execution_sync
from chatup.agents.memory_runtime import MemoryRuntime, build_memory_runtime, build_store
from chatup.agents.utlis import (
    checkpoint_messages_to_chat,
    extract_assistant_reply,
    extract_compaction_summary,
)
from chatup.config import Settings


_MEMORY_SEARCH_LIMIT = 50
_MEMORY_BUCKETS: tuple[tuple[str, str], ...] = (
    ("semantic", "semantic"),
    ("episodes", "episodic"),
    ("profile", "profile"),
    ("procedural", "procedural"),
)

@dataclass
class AppRuntime:
    settings: Settings
    checkpointer: PostgresSaver
    agent: CompiledStateGraph
    store: PostgresStore
    memory: MemoryRuntime = field(repr=False)
    checkpointer_cm: AbstractContextManager[PostgresSaver]
    _store_cm: AbstractContextManager[PostgresStore] | None = field(default=None, repr=False)

    def chat(self, user_id: str, thread_id: str, user_message: str) -> tuple[str, list[BaseMessage]]:
        config = self._chat_config(user_id, thread_id)
        decision = decide_execution_sync(user_message, self.settings)
        input_messages: list[dict[str, str]] = []
        if decision.should_execute:
            input_messages.append(
                {
                    "role": "system",
                    "content": (
                        f"Execution gate: should_execute=True, language={decision.language} ({decision.reason}). "
                        f"You MUST use execute_code_in_sandbox with language='{decision.language}' to execute and verify the result."
                    ),
                }
            )
        input_messages.append({"role": "user", "content": user_message})
        self.agent.invoke(
            {"messages": input_messages},
            config=config,
        )
        snapshot = self.agent.get_state(config)
        messages = (snapshot.values or {}).get("messages") or []
        self.memory.schedule_background(messages, config)
        return extract_assistant_reply(messages), messages

    def get_chat_history(self, user_id: str, thread_id: str) -> list[dict[str, str]]:
        config = self._chat_config(user_id, thread_id)
        snapshot = self.agent.get_state(config)
        messages = (snapshot.values or {}).get("messages") or []
        return checkpoint_messages_to_chat(messages)

    def get_compaction_summary(self, user_id: str, thread_id: str) -> str:
        """Return the latest compaction summary for a thread."""
        config = self._chat_config(user_id, thread_id)
        snapshot = self.agent.get_state(config)
        values = getattr(snapshot, "values", None) or {}
        messages = values.get("messages") or []
        return extract_compaction_summary(messages)

    def compact_thread(self, user_id: str, thread_id: str) -> dict[str, Any]:
        """Manually compact older messages in a thread checkpoint using SummarizationMiddleware."""
        config = self._chat_config(user_id, thread_id)
        snapshot = self.agent.get_state(config)
        values = getattr(snapshot, "values", None) or {}
        messages = list(values.get("messages") or [])
        messages_before = len(messages)

        middleware = build_summarization_middleware(self.settings, manual=True)
        update = middleware.before_model({"messages": messages}, None)  # type: ignore[arg-type]
        if not update or "messages" not in update:
            return {
                "thread_id": thread_id,
                "compacted": False,
                "trigger": "manual",
                "messages_before": messages_before,
                "messages_after": messages_before,
                "summary_preview": "",
                "summary": "",
                "detail": "Nothing to compact yet.",
            }

        self.agent.update_state(config, update)
        after_snapshot = self.agent.get_state(config)
        after_values = getattr(after_snapshot, "values", None) or {}
        after_messages = list(after_values.get("messages") or [])
        messages_after = len(after_messages)
        summary = extract_compaction_summary(after_messages)
        return {
            "thread_id": thread_id,
            "compacted": True,
            "trigger": "manual",
            "messages_before": messages_before,
            "messages_after": messages_after,
            "summary_preview": summary[:240],
            "summary": summary,
            "detail": "Thread compacted.",
        }

    def list_memories(
        self,
        user_id: str,
        *,
        limit: int = _MEMORY_SEARCH_LIMIT,
    ) -> dict[str, list[dict[str, str]]]:
        output: dict[str, list[dict[str, str]]] = {}

        for bucket, segment in _MEMORY_BUCKETS:
            namespace = ("users", user_id, segment)
            items = self.store.search(namespace, limit=limit)
            output[bucket] = [item.dict() for item in items]

        return output

    def list_memories_by_type(
        self,
        user_id: str,
        memory_type: str,
        *,
        limit: int = _MEMORY_SEARCH_LIMIT,
    ) -> list[dict[str, str]]:
        segment_by_bucket = dict(_MEMORY_BUCKETS)
        segment = segment_by_bucket.get(memory_type)
        if segment is None:
            raise ValueError(f"Unknown memory type: {memory_type}")
        namespace = ("users", user_id, segment)
        items = self.store.search(namespace, limit=limit)
        return [item.dict() for item in items]

    def _chat_config(self, user_id: str, thread_id: str) -> RunnableConfig:
        return {
            "configurable": {
                "thread_id": thread_id,
                "langgraph_user_id": user_id,
                "user_id": user_id,
            },
        }

    def close(self) -> None:
        if self._checkpointer_cm is not None:
            self._checkpointer_cm.__exit__(None, None, None)
            self._checkpointer_cm = None

        if self._store_cm is not None:
            self._store_cm.__exit__(None, None, None)
            self._store_cm = None


def create_app_runtime(settings: Settings) -> AppRuntime:
    if settings.openai_api_key:
        os.environ.setdefault("OPENAI_API_KEY", settings.openai_api_key)
    store, store_cm = build_store(settings)
    checkpointer_cm = PostgresSaver.from_conn_string(settings.database_url)
    checkpointer = checkpointer_cm.__enter__()
    checkpointer.setup()
    memory = build_memory_runtime(settings, store)
    agent = build_agent(settings, store, checkpointer)
    return AppRuntime(
        settings=settings,
        checkpointer=checkpointer,
        agent=agent,
        checkpointer_cm=checkpointer_cm,
        store=store,
        _store_cm=store_cm,
        memory=memory,
    )