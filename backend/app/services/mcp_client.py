"""Official MCP Python SDK (2.4.x) Streamable HTTP client wrapper for Twiggy Genie.

Note on mcp 2.4.1 API confirmed in M4:
  - `streamable_http_client()` yields a 2-tuple `(read, write)`.
  - Client response models use snake_case attributes (`server_info`, `input_schema`,
    `is_error`, `structured_content`).
"""

from __future__ import annotations

import json
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


class MCPClientError(Exception):
    """Raised when connecting to or authenticating with the MCP server fails."""

    def __init__(self, code: str, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class MCPToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class MCPToolResult:
    ok: bool
    data: dict[str, Any]
    error_code: str | None = None
    error_message: str | None = None
    duration_ms: int = 0


def _parse_success_payload(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        return dict(structured)
    texts = [c.text for c in (result.content or []) if getattr(c, "type", None) == "text"]
    raw = "\n".join(texts).strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {"result": parsed}
    except json.JSONDecodeError:
        return {"text": raw}


def _parse_error_payload(result: Any) -> tuple[str, str, dict[str, Any]]:
    texts = [c.text for c in (result.content or []) if getattr(c, "type", None) == "text"]
    raw = "\n".join(texts).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, dict):
                return (
                    str(parsed.get("error", "MCP_TOOL_ERROR")),
                    str(parsed.get("message", raw)),
                    parsed,
                )
        except json.JSONDecodeError:
            pass
    return "MCP_TOOL_ERROR", raw or "Tool execution failed.", {"message": raw}


def _contains_unauthorized(exc: BaseException) -> bool:
    """Recursively detect HTTP 401 errors including inside anyio ExceptionGroups."""
    response = getattr(exc, "response", None)
    if getattr(response, "status_code", None) == 401:
        return True
    msg = str(exc)
    if "401" in msg or "Unauthorized" in msg:
        return True
    sub_exceptions = getattr(exc, "exceptions", None)
    if sub_exceptions:
        return any(_contains_unauthorized(sub) for sub in sub_exceptions)
    cause = exc.__cause__ or exc.__context__
    if cause is not None and cause is not exc:
        return _contains_unauthorized(cause)
    return False


class MCPAgentSession:
    """Async context manager holding one authenticated Streamable HTTP MCP session per turn."""

    def __init__(
        self,
        mcp_url: str,
        bearer_token: str,
        *,
        timeout_seconds: float = 20.0,
    ) -> None:
        if not bearer_token or not bearer_token.strip():
            raise MCPClientError("MISSING_TOKEN", "Missing Bearer token for MCP session.", status_code=401)
        self.mcp_url = mcp_url.strip()
        self._bearer_token = bearer_token.strip()
        self._timeout_seconds = timeout_seconds
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    async def __aenter__(self) -> "MCPAgentSession":
        stack = AsyncExitStack()
        last_status_codes: list[int] = []

        async def _track_status(response: httpx2.Response) -> None:
            last_status_codes.append(response.status_code)

        try:
            http_client = await stack.enter_async_context(
                httpx2.AsyncClient(
                    trust_env=False,
                    headers={"Authorization": f"Bearer {self._bearer_token}"},
                    timeout=self._timeout_seconds,
                    event_hooks={"response": [_track_status]},
                )
            )
            read_stream, write_stream = await stack.enter_async_context(
                streamable_http_client(self.mcp_url, http_client=http_client)
            )
            session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
            await session.initialize()
        except Exception as exc:
            await stack.aclose()
            if 401 in last_status_codes or _contains_unauthorized(exc):
                raise MCPClientError(
                    "MCP_UNAUTHORIZED",
                    "MCP server rejected the Bearer token (401 Unauthorized).",
                    status_code=401,
                ) from exc
            raise MCPClientError(
                "MCP_CONNECTION_ERROR",
                "Failed to connect to the Twiggy MCP server.",
                status_code=502,
            ) from exc

        self._stack = stack
        self._session = session
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._stack is not None:
            await self._stack.aclose()
            self._stack = None
            self._session = None

    async def list_tools(self) -> list[MCPToolSpec]:
        if self._session is None:
            raise MCPClientError("SESSION_CLOSED", "MCP session is not open.", status_code=500)
        res = await self._session.list_tools()
        specs: list[MCPToolSpec] = []
        for tool in res.tools:
            schema = getattr(tool, "input_schema", None) or {}
            specs.append(
                MCPToolSpec(
                    name=tool.name,
                    description=tool.description or "",
                    input_schema=dict(schema),
                )
            )
        return specs

    async def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> MCPToolResult:
        if self._session is None:
            raise MCPClientError("SESSION_CLOSED", "MCP session is not open.", status_code=500)
        start = time.perf_counter()
        try:
            res = await self._session.call_tool(tool_name, arguments or {})
        except Exception as exc:
            elapsed = int((time.perf_counter() - start) * 1000)
            return MCPToolResult(
                ok=False,
                data={"error": "MCP_CALL_FAILED", "message": str(exc)},
                error_code="MCP_CALL_FAILED",
                error_message=str(exc),
                duration_ms=elapsed,
            )

        elapsed = int((time.perf_counter() - start) * 1000)
        if getattr(res, "is_error", False):
            code, msg, payload = _parse_error_payload(res)
            return MCPToolResult(
                ok=False,
                data=payload,
                error_code=code,
                error_message=msg,
                duration_ms=elapsed,
            )
        return MCPToolResult(
            ok=True,
            data=_parse_success_payload(res),
            duration_ms=elapsed,
        )
