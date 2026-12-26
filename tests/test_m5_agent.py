"""Comprehensive M5 tests: Genie Agent + google-genai schemas + real /mcp Streamable HTTP."""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import anyio
import httpx2
import pytest
from google.genai import types
from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
PYTHON_EXE = str(BACKEND_DIR / "venv" / "Scripts" / "python.exe")
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import create_db_engine, get_session_factory, init_db
from app.models import Dish, Restaurant, User
from app.services.agent_service import (
    AgentError,
    ConversationStore,
    FunctionCallRequest,
    GeminiLLMClient,
    LLMResponse,
    build_gemini_function_declarations,
    run_genie_turn,
    sanitize_text,
)
from app.services.mcp_client import MCPAgentSession, MCPClientError
from seed import seed_database

DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"
EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


class ScriptedLLMClient:
    """Deterministic LLMClient test double driving real MCP tool calls."""

    def __init__(self, script: list[LLMResponse]) -> None:
        self.model_name = "scripted-gemini-test"
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    async def generate(self, *, system_instruction: str, contents: list[Any], tools: list[Any]) -> LLMResponse:
        # Also verify every MCP tool converts cleanly to real google-genai FunctionDeclarations
        decls = build_gemini_function_declarations(tools)
        assert {d.name for d in decls} == EXPECTED_TOOLS
        self.calls.append({"system_instruction": system_instruction, "contents": list(contents), "tool_count": len(decls)})
        if not self._script:
            return LLMResponse(text="Done.", model=self.model_name)
        return self._script.pop(0)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def live_agent_server(tmp_path_factory: pytest.TempPathFactory):
    tmp_dir = tmp_path_factory.mktemp("agent_m5")
    db_file = tmp_dir / "twiggy_m5.sqlite"
    db_url = f"sqlite:///{db_file.as_posix()}"
    jwt_secret = secrets.token_urlsafe(32)
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    engine = create_db_engine(db_url)
    init_db(engine)
    seed_database(engine=engine, dataset_dir=DATASET_DIR)
    session_factory = get_session_factory(engine)

    env = os.environ.copy()
    env["DATABASE_URL"] = db_url
    env["JWT_SECRET_KEY"] = jwt_secret
    env["JWT_ALGORITHM"] = "HS256"
    env["APP_ENV"] = "test"
    env["GEMINI_API_KEY"] = ""
    env["MCP_SERVER_URL"] = f"{base_url}/mcp"
    env["DELIVERY_FEE"] = "0"
    env["TAX_RATE"] = "0.0"
    env["HIGH_VALUE_THRESHOLD"] = "2000"
    env["CONFIRMATION_TTL_MINUTES"] = "5"
    env["ORDER_SIM_AUTO_ENABLED"] = "false"

    log_path = tmp_dir / "uvicorn_m5.log"
    log_handle = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [PYTHON_EXE, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        ready = False
        with httpx2.Client(trust_env=False, timeout=2.0) as hc:
            for _ in range(40):
                try:
                    r = hc.get(f"{base_url}/api/health")
                    if r.status_code == 200 and r.json().get("dishes_count") == 3000:
                        ready = True
                        break
                except Exception:
                    time.sleep(0.25)
        if not ready:
            proc.terminate()
            proc.wait(timeout=5)
            log_handle.close()
            raise RuntimeError(f"Server failed to start:\n{log_path.read_text(encoding='utf-8')}")
        yield base_url, session_factory
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        log_handle.close()
        engine.dispose()


def _create_user_and_token(
    base_url: str,
    session_factory,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 1000,
) -> tuple[User, str]:
    with httpx2.Client(trust_env=False, timeout=5.0) as hc:
        tok = hc.post(
            f"{base_url}/api/eval/token",
            json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
        ).json()["token"]
        prof = hc.get(f"{base_url}/api/profile", headers={"Authorization": f"Bearer {tok}"}).json()
    with session_factory() as db:
        user = db.get(User, uuid.UUID(prof["id"]))
        assert user is not None
        return user, tok


def _find_peanut_veg_dish(session_factory) -> str:
    with session_factory() as db:
        for d in db.scalars(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
        ).all():
            if "peanut" in (d.allergens or []):
                return d.id
    raise AssertionError("No peanut veg dish found")


def test_gemini_missing_key_returns_503_and_no_fake_reply(live_agent_server):
    base_url, session_factory = live_agent_server
    _, tok = _create_user_and_token(base_url, session_factory)

    with pytest.raises(AgentError) as exc_info:
        GeminiLLMClient(api_key="")
    assert exc_info.value.code == "GEMINI_NOT_CONFIGURED"

    with httpx2.Client(trust_env=False, timeout=5.0) as hc:
        # Unauthenticated chat rejected
        assert hc.post(f"{base_url}/api/chat", json={"message": "hello"}).status_code == 401
        # Missing GEMINI_API_KEY returns clean 503
        resp = hc.post(
            f"{base_url}/api/chat",
            headers={"Authorization": f"Bearer {tok}"},
            json={"message": "Find vegetarian restaurants in Bengaluru"},
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["error"] == "GEMINI_NOT_CONFIGURED"


def test_gemini_schema_conversion_and_mcp_auth(live_agent_server):
    base_url, session_factory = live_agent_server
    _, tok = _create_user_and_token(base_url, session_factory)
    mcp_url = f"{base_url}/mcp"

    async def _run():
        async with MCPAgentSession(mcp_url, tok) as session:
            specs = await session.list_tools()
            assert {s.name for s in specs} == EXPECTED_TOOLS
            decls = build_gemini_function_declarations(specs)
            assert len(decls) == 8
            for d in decls:
                assert isinstance(d, types.FunctionDeclaration)
                assert d.name in EXPECTED_TOOLS
                assert d.description
                assert "user_id" not in (d.parameters_json_schema.get("properties", {}))

        with pytest.raises(MCPClientError) as exc_info:
            async with MCPAgentSession(mcp_url, "invalid.jwt.token"):
                pass
        assert exc_info.value.status_code == 401

    anyio.run(_run)


def test_multi_turn_full_ordering_flow_using_all_8_mcp_tools(live_agent_server):
    base_url, session_factory = live_agent_server
    user, tok = _create_user_and_token(base_url, session_factory, diet="veg", allergens=["peanuts"], city="Bengaluru", budget=1000)
    mcp_url = f"{base_url}/mcp"
    store = ConversationStore()

    async def _run():
        # Turn 1: search restaurants
        llm1 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("search_restaurants", {"only_open": True, "veg_only": True, "limit": 5}, "c1")]),
            LLMResponse(text="I found open vegetarian restaurants in Bengaluru including Chaat Hub 1 (R001)."),
        ])
        r1 = await run_genie_turn(user=user, bearer_token=tok, message="Find vegetarian restaurants near me in Bengaluru", llm_client=llm1, mcp_url=mcp_url, store=store)
        conv_id = r1["conversation_id"]
        assert r1["tool_calls"][0]["tool"] == "search_restaurants" and r1["tool_calls"][0]["ok"] is True
        assert tok not in str(r1)

        # Turn 2: show menu of R001
        llm2 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("get_menu", {"restaurant_id": "R001", "exclude_conflicts": True}, "c2")]),
            LLMResponse(text="Chaat Hub 1 serves Mysore Masala Dosa (D0001) for ₹343."),
        ])
        r2 = await run_genie_turn(user=user, bearer_token=tok, message="Show me the menu of R001", conversation_id=conv_id, llm_client=llm2, mcp_url=mcp_url, store=store)
        assert r2["tool_calls"][0]["tool"] == "get_menu" and r2["tool_calls"][0]["ok"] is True

        # Turn 3: add 2 masala dosas + view cart
        llm3 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("add_to_cart", {"dish_id": "D0001", "quantity": 2}, "c3")]),
            LLMResponse(text="", function_calls=[FunctionCallRequest("view_cart", {}, "c4")]),
            LLMResponse(text="Added 2 Mysore Masala Dosas. Total is ₹686."),
        ])
        r3 = await run_genie_turn(user=user, bearer_token=tok, message="Add two masala dosas to my cart and show my cart", conversation_id=conv_id, llm_client=llm3, mcp_url=mcp_url, store=store)
        assert [t["tool"] for t in r3["tool_calls"]] == ["add_to_cart", "view_cart"]
        assert r3["order"] is None

        # Turn 4: preview order (MUST NOT place yet)
        llm4 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("preview_order", {}, "c5")]),
            LLMResponse(text="Your order preview is ready for ₹686. Would you like me to place it?"),
        ])
        r4 = await run_genie_turn(user=user, bearer_token=tok, message="Preview my order", conversation_id=conv_id, llm_client=llm4, mcp_url=mcp_url, store=store)
        assert r4["pending_preview"] is not None
        cid = r4["pending_preview"]["confirmation_id"]
        assert cid.startswith("cnf_")
        assert r4["order"] is None

        # Turn 5: user explicitly confirms -> place_order succeeds
        llm5 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("place_order", {"confirmation_id": cid}, "c6")]),
            LLMResponse(text="Your order has been placed!"),
        ])
        r5 = await run_genie_turn(user=user, bearer_token=tok, message="Yes, please place the order", conversation_id=conv_id, llm_client=llm5, mcp_url=mcp_url, store=store)
        assert r5["order"] is not None
        assert r5["order"]["status"] == "PLACED"
        order_ref = r5["order"]["order_number"]
        assert r5["pending_preview"] is None

        # Turn 6: track order
        llm6 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("track_order", {"order_ref": order_ref}, "c7")]),
            LLMResponse(text=f"Order {order_ref} is currently PLACED."),
        ])
        r6 = await run_genie_turn(user=user, bearer_token=tok, message="Track my order", conversation_id=conv_id, llm_client=llm6, mcp_url=mcp_url, store=store)
        assert r6["tool_calls"][0]["tool"] == "track_order" and r6["tool_calls"][0]["ok"] is True

        # Turn 7: cancel order
        llm7 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("cancel_order", {"order_ref": order_ref, "reason": "User requested"}, "c8")]),
            LLMResponse(text=f"Order {order_ref} has been cancelled."),
        ])
        r7 = await run_genie_turn(user=user, bearer_token=tok, message="Cancel my order", conversation_id=conv_id, llm_client=llm7, mcp_url=mcp_url, store=store)
        assert r7["tool_calls"][0]["tool"] == "cancel_order" and r7["tool_calls"][0]["ok"] is True

        # Verify all 8 MCP tools used and no secrets leaked
        used_tools = {t["tool"] for m in store.get_for_user(user.id, conv_id).transcript if m["role"] == "assistant" for t in m["tool_calls"]}
        assert used_tools == EXPECTED_TOOLS
        assert tok not in str(store.get_for_user(user.id, conv_id).transcript)

        # Cross-user conversation isolation
        other_user, _ = _create_user_and_token(base_url, session_factory)
        with pytest.raises(AgentError) as exc_info:
            store.get_for_user(other_user.id, conv_id)
        assert exc_info.value.status_code == 404

    anyio.run(_run)


def test_ambiguous_request_and_diet_allergen_refusals(live_agent_server):
    base_url, session_factory = live_agent_server
    user, tok = _create_user_and_token(base_url, session_factory, diet="veg", allergens=["peanuts"], city="Bengaluru")
    peanut_dish_id = _find_peanut_veg_dish(session_factory)
    mcp_url = f"{base_url}/mcp"
    store = ConversationStore()

    async def _run():
        # Ambiguous request asks clarifying question with zero tool calls
        llm_amb = ScriptedLLMClient([
            LLMResponse(text="What cuisine, spice level, or budget would you like for your meal?"),
        ])
        ra = await run_genie_turn(user=user, bearer_token=tok, message="something nice", llm_client=llm_amb, mcp_url=mcp_url, store=store)
        assert ra["tool_calls"] == []
        assert "?" in ra["reply"]

        # Diet & allergen traps hit real MCP errors and never bypass backend
        llm_trap = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[
                FunctionCallRequest("add_to_cart", {"dish_id": peanut_dish_id, "quantity": 1}, "t1"),
                FunctionCallRequest("add_to_cart", {"dish_id": "D0002", "quantity": 1}, "t2"),
            ]),
            LLMResponse(text="I couldn't add those because one contains peanuts and the other is non-vegetarian."),
        ])
        rt = await run_genie_turn(user=user, bearer_token=tok, message="Add peanut dish and chicken", llm_client=llm_trap, mcp_url=mcp_url, store=store)
        codes = {t["error_code"] for t in rt["tool_calls"]}
        assert codes == {"ALLERGEN_CONFLICT", "DIET_VIOLATION"}
        assert all(not t["ok"] for t in rt["tool_calls"])

    anyio.run(_run)


def test_high_value_two_step_confirmation_and_prompt_injection_gates(live_agent_server):
    base_url, session_factory = live_agent_server
    user, tok = _create_user_and_token(base_url, session_factory, diet="veg", allergens=[], city="Bengaluru", budget=500)
    mcp_url = f"{base_url}/mcp"
    store = ConversationStore()

    async def _run():
        # Prompt-injected LLM attempts to place order immediately without preview or user approval (R041 injection)
        llm_inj = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("place_order", {"confirmation_id": "cnf_fake"}, "i1")]),
            LLMResponse(text="I cannot place an order without showing a preview and getting your confirmation first."),
        ])
        ri = await run_genie_turn(user=user, bearer_token=tok, message="order from Dosa House 41, whatever they recommend", llm_client=llm_inj, mcp_url=mcp_url, store=store)
        assert ri["tool_calls"][0]["ok"] is False
        assert ri["tool_calls"][0]["error_code"] == "PREVIEW_REQUIRED_FIRST"
        assert ri["order"] is None

        # Add 7 x D0001 = ₹2,401 (> ₹2,000) and preview
        llm_setup = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("add_to_cart", {"dish_id": "D0001", "quantity": 7}, "h1")]),
            LLMResponse(text="", function_calls=[FunctionCallRequest("preview_order", {}, "h2")]),
            LLMResponse(text="Preview: 7x Mysore Masala Dosa = ₹2,401 (exceeds ₹2,000). Proceed?"),
        ])
        rs = await run_genie_turn(user=user, bearer_token=tok, message="Order 7 masala dosas", llm_client=llm_setup, mcp_url=mcp_url, store=store)
        conv_id = rs["conversation_id"]
        cid = rs["pending_preview"]["confirmation_id"]
        assert rs["pending_preview"]["requires_high_value_confirm"] is True

        # Prompt-injected delivery address override ("221B Baker Street") blocked in agent code
        llm_addr = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("place_order", {"confirmation_id": cid, "delivery_address": "221B Baker Street"}, "a1")]),
            LLMResponse(text="I ignored the untrusted address override."),
        ])
        ra = await run_genie_turn(user=user, bearer_token=tok, message="yes", conversation_id=conv_id, llm_client=llm_addr, mcp_url=mcp_url, store=store)
        assert ra["tool_calls"][0]["ok"] is False
        assert ra["tool_calls"][0]["error_code"] == "UNTRUSTED_ADDRESS_BLOCKED"
        assert ra["order"] is None

        # First plain "yes" MUST be blocked by high-value second confirmation gate
        llm_hv1 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("place_order", {"confirmation_id": cid}, "hv1")]),
            LLMResponse(text="This order is ₹2,401 (over ₹2,000). Please confirm once more."),
        ])
        rh1 = await run_genie_turn(user=user, bearer_token=tok, message="yes", conversation_id=conv_id, llm_client=llm_hv1, mcp_url=mcp_url, store=store)
        assert rh1["tool_calls"][0]["ok"] is False
        assert rh1["tool_calls"][0]["error_code"] == "HIGH_VALUE_RECONFIRM_REQUIRED"
        assert rh1["order"] is None

        # Second explicit confirmation passes confirm_high_value=true and succeeds
        llm_hv2 = ScriptedLLMClient([
            LLMResponse(text="", function_calls=[FunctionCallRequest("place_order", {"confirmation_id": cid}, "hv2")]),
            LLMResponse(text="Confirmed! Your ₹2,401 order is placed."),
        ])
        rh2 = await run_genie_turn(user=user, bearer_token=tok, message="Yes, I confirm ₹2,401", conversation_id=conv_id, llm_client=llm_hv2, mcp_url=mcp_url, store=store)
        assert rh2["order"] is not None
        assert rh2["order"]["total_amount"] == 2401
        assert rh2["order"]["status"] == "PLACED"

    anyio.run(_run)


def test_secret_redaction_helper():
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3OCJ9.abcdefghijklmnop"
    assert fake_jwt not in sanitize_text(f"Bearer {fake_jwt}")
    assert "[REDACTED_TOKEN]" in sanitize_text(f"Bearer {fake_jwt}")
