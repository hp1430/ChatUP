from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from chatup.api.deps import AppRuntimeDep, PoolDep, UserIdDep
from chatup.schemas.api import (
    ChatRequest,
    ChatResponse,
    CompactionSummaryResponse,
    CompactThreadResult,
    MessageItem,
    MessageResponse,
)
from chatup.services.chat import (
    chat_once,
    chat_stream,
    compact_thread_history,
    get_thread_compaction,
    get_thread_messages,
)

router = APIRouter(prefix="/api/threads", tags=["chat"])

@router.get("/{thread_id}/messages", response_model=MessageResponse)
async def list_thread_messages(
    thread_id: str,
    user_id: UserIdDep,
    pool: PoolDep,
    runtime: AppRuntimeDep,
) -> MessageResponse:
    try:
        messages = await get_thread_messages(
            pool=pool,
            runtime=runtime,
            thread_id=thread_id,
            user_id=user_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    return MessageResponse(
        thread_id=thread_id,
        messages=[MessageItem.model_validate(m) for m in messages],
    )


@router.get("/{thread_id}/compaction", response_model=CompactionSummaryResponse)
async def get_compaction_summary(
    thread_id: str,
    user_id: UserIdDep,
    pool: PoolDep,
    runtime: AppRuntimeDep,
) -> CompactionSummaryResponse:
    try:
        compaction = await get_thread_compaction(
            pool=pool,
            runtime=runtime,
            thread_id=thread_id,
            user_id=user_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    return CompactionSummaryResponse.model_validate(compaction)


@router.post("/{thread_id}/compact", response_model=CompactThreadResult)
async def compact_thread(
    thread_id: str,
    user_id: UserIdDep,
    pool: PoolDep,
    runtime: AppRuntimeDep,
) -> CompactThreadResult:
    try:
        result = await compact_thread_history(
            pool=pool,
            runtime=runtime,
            thread_id=thread_id,
            user_id=user_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    return CompactThreadResult.model_validate(result)


@router.post("/{thread_id}/chat", response_model=ChatResponse)
async def send_message(
    thread_id: str,
    body: ChatRequest,
    user_id: UserIdDep,
    pool: PoolDep,
    runtime: AppRuntimeDep,
) -> ChatResponse:
    try:
        result = await chat_once(
            pool=pool,
            runtime=runtime,
            thread_id=thread_id,
            user_id=user_id,
            message=body.message.strip(),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    return ChatResponse(
        reply=result["reply"],
        thread_id=result["thread_id"],
    )


@router.post("/{thread_id}/chat/stream")
async def stream_chat_in_thread(
    thread_id: str,
    body: ChatRequest,
    pool: PoolDep,
    runtime: AppRuntimeDep,
    user_id: UserIdDep,
) -> StreamingResponse:
    return StreamingResponse(
        chat_stream(
            pool=pool,
            runtime=runtime,
            user_id=user_id,
            thread_id=thread_id,
            message=body.message.strip(),
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )