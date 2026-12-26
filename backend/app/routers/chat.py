"""Authenticated Genie AI Agent chat endpoints (uses the real /mcp server)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials

from app.dependencies import bearer_scheme, get_current_user
from app.models import User
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.agent_service import AgentError, conversation_store, run_genie_turn
from app.services.mcp_client import MCPClientError

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat_with_genie(
    payload: ChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
) -> ChatResponse:
    """Send a natural-language message to Twiggy Genie using the caller's Bearer JWT on /mcp."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        result = await run_genie_turn(
            user=current_user,
            bearer_token=credentials.credentials,
            message=payload.message,
            conversation_id=payload.conversation_id,
        )
        return ChatResponse(**result)
    except (AgentError, MCPClientError) as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"error": exc.code, "message": exc.message},
        ) from exc


@router.get("/sessions")
def list_chat_sessions(current_user: User = Depends(get_current_user)) -> dict:
    sessions = conversation_store.list_for_user(current_user.id)
    return {"total": len(sessions), "sessions": sessions}


@router.get("/sessions/{conversation_id}")
def get_chat_session(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        state = conversation_store.get_for_user(current_user.id, conversation_id)
    except AgentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return {
        "conversation_id": state.conversation_id,
        "messages": state.transcript,
        "pending_preview": state.pending_preview,
        "last_order_ref": state.last_order_ref,
        "created_at": state.created_at,
        "updated_at": state.updated_at,
    }


@router.delete("/sessions/{conversation_id}")
def delete_chat_session(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        conversation_store.delete_for_user(current_user.id, conversation_id)
    except AgentError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return {"deleted": True, "conversation_id": conversation_id}
