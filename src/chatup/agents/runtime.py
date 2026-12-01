from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
import os

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.postgres import PostgresStore

from chatup.agents.build import build_agent
from chatup.agents.memory_runtime import build_store
from chatup.agents.utlis import checkpoint_messages_to_chat, extract_assistant_reply
from chatup.config import Settings


@dataclass
class AppRuntime:
    settings: Settings
    checkpointer: PostgresSaver
    agent: CompiledStateGraph
    checkpointer_cm: AbstractContextManager[PostgresSaver]
    store: PostgresStore

    def chat(self, user_id: str, thread_id: str, user_message: str) -> tuple[str, list[BaseMessage]]:
        config = self._chat_config(user_id, thread_id)
        self.agent.invoke(
            {"messages": [{"role": "user", "content": user_message}]},
            config=config,
        )
        snapshot = self.agent.get_state(config)
        messages = (snapshot.values or {}).get("messages") or []
        return extract_assistant_reply(messages), messages

    def get_chat_history(self, user_id: str, thread_id: str) -> list[dict[str, str]]:
        config = self._chat_config(user_id, thread_id)
        snapshot = self.agent.get_state(config)
        messages = (snapshot.values or {}).get("messages") or []
        return checkpoint_messages_to_chat(messages)

    def _chat_config(self, user_id: str, thread_id: str) -> RunnableConfig:
        return {
            "configurable": {
                "thread_id": thread_id,
                "langgraph_user_id": user_id,
                "user_id": user_id,
            },
        }


def create_app_runtime(settings: Settings) -> AppRuntime:
    if settings.openai_api_key:
        os.environ.setdefault("OPENAI_API_KEY", settings.openai_api_key)
    store = build_store(settings)
    checkpointer_cm = PostgresSaver.from_conn_string(settings.database_url)
    checkpointer = checkpointer_cm.__enter__()
    checkpointer.setup()
    agent = build_agent(settings, store, checkpointer)
    return AppRuntime(
        settings=settings,
        checkpointer=checkpointer,
        agent=agent,
        checkpointer_cm=checkpointer_cm,
        store=store,
    )