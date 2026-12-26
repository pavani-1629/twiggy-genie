"""Pydantic schemas for M5 Genie AI Agent chat endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)


class ToolCallTrace(BaseModel):
    tool: str
    arguments: dict[str, Any]
    ok: bool
    summary: str
    error_code: str | None = None
    duration_ms: int = 0


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    tool_calls: list[ToolCallTrace]
    pending_preview: dict[str, Any] | None = None
    order: dict[str, Any] | None = None
    model: str
    usage: dict[str, int] | None = None
