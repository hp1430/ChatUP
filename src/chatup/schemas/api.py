from pydantic import BaseModel, Field
from typing import Literal

class LoginRequest(BaseModel):
    user_id: str = Field(..., description="The user ID")
    display_name: str = Field(..., description="The display name")

class UserResponse(BaseModel):
    user_id: str = Field(..., description="The user ID")
    display_name: str = Field(..., description="The display name")

class ThreadCreate(BaseModel):
    title: str = Field("New Thread", description="The title of the thread")

class ThreadUpdate(BaseModel):
    title: str = Field(..., description="The title of the thread")

class ThreadResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    title: str = Field(..., description="The title of the thread")
    created_at: str | None = Field(None, description="The creation timestamp")
    updated_at: str | None = Field(None, description="The last update timestamp")

class MessageItem(BaseModel):
    role: Literal["user", "assistant"] = Field(..., description="The role of the message")
    content: str = Field(..., description="The content of the message")

class MessageResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    messages: list[MessageItem]

class ChatRequest(BaseModel):
    message: str = Field(..., description="The message to send")

class ChatResponse(BaseModel):
    reply: str = Field(..., description="The reply to the message")
    thread_id: str = Field(..., description="The thread ID")

MemoryType = Literal["semantic", "episodes", "profile", "procedural"]

class MemoryByTypeResponse(BaseModel):
    memory_type: MemoryType = Field(..., description="The type of memory")
    items: list[dict] = Field(..., description="The memory items")
class MemoryListReponse(BaseModel):
    semantic: list[dict] = Field(..., description="The semantic memory")
    episodes: list[dict] = Field(..., description="The episodes memory")
    profile: list[dict] = Field(..., description="The profile memory")
    procedural: list[dict] = Field(..., description="The procedural memory")


class CompactionSummaryResponse(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    has_compaction: bool = Field(..., description="Whether the thread has a compaction summary")
    summary: str | None = Field(None, description="The latest compaction summary")


class CompactThreadResult(BaseModel):
    thread_id: str = Field(..., description="The thread ID")
    compacted: bool = Field(..., description="Whether the thread was compacted")
    trigger: str = Field(..., description="How compaction was triggered")
    messages_before: int = Field(..., description="Message count before compaction")
    messages_after: int = Field(..., description="Message count after compaction")
    summary_preview: str = Field("", description="Preview of the compaction summary")
    summary: str = Field("", description="Full compaction summary")
    detail: str = Field("", description="Human-readable status detail")
