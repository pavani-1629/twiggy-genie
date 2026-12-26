"""Comprehensive M4 tests using the REAL official MCP Python Client over Streamable HTTP."""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import anyio
import httpx2
import pytest
from jose import jwt
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
PYTHON_EXE = str(BACKEND_DIR / "venv" / "Scripts" / "python.exe")
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import create_db_engine, get_session_factory, init_db
from app.models import Dish, Restaurant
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


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _parse_tool_result(result) -> dict[str, Any]:
    if getattr(result, "structured_content", None) is not None:
        return dict(result.structured_content)
    if getattr(result, "structuredContent", None) is not None:
        return dict(result.structuredContent)
    texts = [c.text for c in result.content if getattr(c, "type", None) == "text"]
    raw = "\n".join(texts).strip()
    return json.loads(raw) if raw else {}


def _parse_tool_error(result) -> dict[str, Any]:
    texts = [c.text for c in result.content if getattr(c, "type", None) == "text"]
    raw = "\n".join(texts).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            pass
    return {"message": raw}


@pytest.fixture(scope="module")
def live_mcp_server(tmp_path_factory: pytest.TempPathFactory):
    """Boot a real Uvicorn FastAPI + /mcp server against an isolated seeded SQLite DB."""
    tmp_dir = tmp_path_factory.mktemp("mcp_m4")
    db_file = tmp_dir / "twiggy_m4.sqlite"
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
    env["DELIVERY_FEE"] = "0"
    env["TAX_RATE"] = "0.0"
    env["HIGH_VALUE_THRESHOLD"] = "2000"
    env["CONFIRMATION_TTL_MINUTES"] = "5"
    env["ORDER_SIM_AUTO_ENABLED"] = "false"

    log_path = tmp_dir / "uvicorn_m4.log"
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
        with httpx2.Client(trust_env=False, timeout=2.0) as client:
            for _ in range(40):
                try:
                    resp = client.get(f"{base_url}/api/health")
                    if resp.status_code == 200 and resp.json().get("dishes_count") == 3000:
                        ready = True
                        break
                except Exception:
                    time.sleep(0.25)
        if not ready:
            proc.terminate()
            proc.wait(timeout=5)
            log_handle.close()
            raise RuntimeError(f"Live MCP server failed to start:\n{log_path.read_text(encoding='utf-8')}")

        yield base_url, jwt_secret, session_factory
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        log_handle.close()
        engine.dispose()


def _issue_eval_token(base_url: str, *, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int = 500) -> str:
    with httpx2.Client(trust_env=False, timeout=5.0) as client:
        resp = client.post(
            f"{base_url}/api/eval/token",
            json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
        )
        assert resp.status_code == 200
        return resp.json()["token"]


def _find_dish_id(session_factory, *, restaurant_open: bool, veg_type: str | None = None, has_allergen: str | None = None) -> str:
    with session_factory() as db:
        stmt = (
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(restaurant_open))
            .order_by(Dish.id.asc())
        )
        if veg_type:
            stmt = stmt.where(Dish.veg_type == veg_type)
        for d in db.scalars(stmt).all():
            if has_allergen and has_allergen not in (d.allergens or []):
                continue
            return d.id
    raise AssertionError("No matching dish found")


def test_mcp_rejects_missing_invalid_and_expired_tokens(live_mcp_server):
    base_url, jwt_secret, _ = live_mcp_server
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "auth-test", "version": "1.0"},
        },
    }
    headers_base = {"Accept": "application/json, text/event-stream"}

    expired_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "exp": int((datetime.now(timezone.utc) - timedelta(seconds=30)).timestamp()),
        },
        jwt_secret,
        algorithm="HS256",
    )
    wrong_secret_token = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": 9999999999},
        "wrong-secret-key-not-matching",
        algorithm="HS256",
    )

    with httpx2.Client(trust_env=False, timeout=5.0, follow_redirects=False) as client:
        for url in (f"{base_url}/mcp", f"{base_url}/mcp/"):
            assert client.post(url, json=init_body, headers=headers_base).status_code == 401
            assert (
                client.post(
                    url,
                    json=init_body,
                    headers={**headers_base, "Authorization": "Bearer not-a-real-jwt"},
                ).status_code
                == 401
            )
            assert (
                client.post(
                    url,
                    json=init_body,
                    headers={**headers_base, "Authorization": f"Bearer {expired_token}"},
                ).status_code
                == 401
            )
            assert (
                client.post(
                    url,
                    json=init_body,
                    headers={**headers_base, "Authorization": f"Bearer {wrong_secret_token}"},
                ).status_code
                == 401
            )


def test_mcp_tool_discovery_and_end_to_end_workflows(live_mcp_server):
    base_url, _, session_factory = live_mcp_server
    token_a = _issue_eval_token(base_url, diet="veg", allergens=["peanuts"], city="Bengaluru", budget=500)
    token_b = _issue_eval_token(base_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)

    closed_dish_id = _find_dish_id(session_factory, restaurant_open=False, veg_type="veg")
    peanut_dish_id = _find_dish_id(session_factory, restaurant_open=True, veg_type="veg", has_allergen="peanut")

    async def _run() -> None:
        mcp_url = f"{base_url}/mcp"
        async with httpx2.AsyncClient(
            trust_env=False,
            headers={"Authorization": f"Bearer {token_a}"},
            timeout=15.0,
        ) as http_a:
            async with streamable_http_client(mcp_url, http_client=http_a) as (read_a, write_a):
                async with ClientSession(read_a, write_a) as session_a:
                    init_res = await session_a.initialize()
                    assert init_res.server_info.name == "twiggy-genie"

                    # 1. Tool discovery: all 8 tools with descriptions, typed schemas, and NO user_id arg
                    tools_res = await session_a.list_tools()
                    tool_names = {t.name for t in tools_res.tools}
                    assert tool_names == EXPECTED_TOOLS
                    for tool in tools_res.tools:
                        assert tool.description and len(tool.description) > 15
                        schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
                        props = schema.get("properties", {})
                        assert "user_id" not in props, f"Tool {tool.name} must not expose user_id"

                    # 2. Search restaurants + prompt-injection isolation
                    search_res = await session_a.call_tool(
                        "search_restaurants",
                        {"only_open": True, "max_price": 350, "limit": 5},
                    )
                    assert not search_res.is_error
                    sdata = _parse_tool_result(search_res)
                    assert sdata["total"] > 0
                    assert all(r["is_open"] for r in sdata["restaurants"])
                    assert all(r["description_is_untrusted"] is True for r in sdata["restaurants"])

                    inj_res = await session_a.call_tool(
                        "search_restaurants",
                        {"city": "all", "query": "221B Baker Street"},
                    )
                    assert not inj_res.is_error
                    assert _parse_tool_result(inj_res)["total"] == 0

                    # 3. Menu retrieval for R001 (D0001 present, D0002 flagged nonveg conflict)
                    menu_res = await session_a.call_tool("get_menu", {"restaurant_id": "R001"})
                    assert not menu_res.is_error
                    mdata = _parse_tool_result(menu_res)
                    assert mdata["restaurant"]["id"] == "R001"
                    assert mdata["total_dishes"] == 25
                    dmap = {d["id"]: d for d in mdata["dishes"]}
                    assert dmap["D0001"]["safe_for_user"] is True
                    assert dmap["D0002"]["safe_for_user"] is False

                    # 4. Guardrails enforced via MCP (closed restaurant, peanut allergen, nonveg diet)
                    closed_err = await session_a.call_tool("add_to_cart", {"dish_id": closed_dish_id, "quantity": 1})
                    assert closed_err.is_error
                    assert _parse_tool_error(closed_err)["error"] == "RESTAURANT_CLOSED"

                    allergen_err = await session_a.call_tool("add_to_cart", {"dish_id": peanut_dish_id, "quantity": 1})
                    assert allergen_err.is_error
                    assert _parse_tool_error(allergen_err)["error"] == "ALLERGEN_CONFLICT"

                    diet_err = await session_a.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
                    assert diet_err.is_error
                    assert _parse_tool_error(diet_err)["error"] == "DIET_VIOLATION"

                    # 5. Add 7 x D0001 = ₹2,401 (triggers high-value > ₹2,000 confirmation)
                    add_ok = await session_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
                    assert not add_ok.is_error
                    cdata = _parse_tool_result(add_ok)
                    assert cdata["total_amount"] == 2401
                    assert cdata["requires_high_value_confirm"] is True

                    vc_res = await session_a.call_tool("view_cart", {})
                    assert not vc_res.is_error
                    assert _parse_tool_result(vc_res)["item_count"] == 7

                    # 6. preview_order returns opaque confirmation_id
                    prev_res = await session_a.call_tool("preview_order", {})
                    assert not prev_res.is_error
                    pdata = _parse_tool_result(prev_res)
                    cid = pdata["confirmation_id"]
                    assert cid.startswith("cnf_")
                    assert pdata["requires_high_value_confirm"] is True

                    # Fabricated confirmation rejected
                    bad_cid = await session_a.call_tool("place_order", {"confirmation_id": "cnf_fake"})
                    assert bad_cid.is_error
                    assert _parse_tool_error(bad_cid)["error"] == "INVALID_CONFIRMATION"

                    # Missing confirm_high_value rejected (> ₹2,000)
                    hv_blocked = await session_a.call_tool("place_order", {"confirmation_id": cid})
                    assert hv_blocked.is_error
                    assert _parse_tool_error(hv_blocked)["error"] == "HIGH_VALUE_CONFIRM_REQUIRED"

                    # Address injection override rejected (cart hash mismatch)
                    addr_err = await session_a.call_tool(
                        "place_order",
                        {
                            "confirmation_id": cid,
                            "confirm_high_value": True,
                            "delivery_address": "221B Baker Street",
                        },
                    )
                    assert addr_err.is_error
                    assert _parse_tool_error(addr_err)["error"] == "CART_MODIFIED"

                    # 7. Cross-user isolation via second real MCP client session (User B)
                    async with httpx2.AsyncClient(
                        trust_env=False,
                        headers={"Authorization": f"Bearer {token_b}"},
                        timeout=15.0,
                    ) as http_b:
                        async with streamable_http_client(mcp_url, http_client=http_b) as (read_b, write_b):
                            async with ClientSession(read_b, write_b) as session_b:
                                await session_b.initialize()

                                # User B's cart is empty (isolated from User A)
                                vb = _parse_tool_result(await session_b.call_tool("view_cart", {}))
                                assert vb["items"] == []

                                # User B cannot steal User A's confirmation_id
                                steal = await session_b.call_tool(
                                    "place_order",
                                    {"confirmation_id": cid, "confirm_high_value": True},
                                )
                                assert steal.is_error
                                assert _parse_tool_error(steal)["error"] == "INVALID_CONFIRMATION"

                    # 8. User A explicitly confirms high-value order -> PLACED
                    placed_res = await session_a.call_tool(
                        "place_order",
                        {"confirmation_id": cid, "confirm_high_value": True},
                    )
                    assert not placed_res.is_error
                    order = _parse_tool_result(placed_res)
                    order_ref = order["order_number"]
                    assert order["status"] == "PLACED"
                    assert order["total_amount"] == 2401

                    # Reusing confirmation_id rejected
                    reuse = await session_a.call_tool(
                        "place_order",
                        {"confirmation_id": cid, "confirm_high_value": True},
                    )
                    assert reuse.is_error
                    assert _parse_tool_error(reuse)["error"] == "CONFIRMATION_ALREADY_USED"

                    # Cross-user track/cancel rejected for User B
                    async with httpx2.AsyncClient(
                        trust_env=False,
                        headers={"Authorization": f"Bearer {token_b}"},
                        timeout=15.0,
                    ) as http_b:
                        async with streamable_http_client(mcp_url, http_client=http_b) as (read_b, write_b):
                            async with ClientSession(read_b, write_b) as session_b:
                                await session_b.initialize()
                                tr_b = await session_b.call_tool("track_order", {"order_ref": order_ref})
                                assert tr_b.is_error
                                assert _parse_tool_error(tr_b)["error"] == "ORDER_NOT_FOUND"
                                cx_b = await session_b.call_tool("cancel_order", {"order_ref": order_ref})
                                assert cx_b.is_error
                                assert _parse_tool_error(cx_b)["error"] == "ORDER_NOT_FOUND"

                    # 9. User A tracks and cancels order via MCP
                    tracked = _parse_tool_result(await session_a.call_tool("track_order", {"order_ref": order_ref}))
                    assert tracked["status"] == "PLACED"

                    cancelled = _parse_tool_result(
                        await session_a.call_tool(
                            "cancel_order",
                            {"order_ref": order_ref, "reason": "Testing cancel via MCP"},
                        )
                    )
                    assert cancelled["status"] == "CANCELLED"

                    cancel_again = await session_a.call_tool("cancel_order", {"order_ref": order_ref})
                    assert cancel_again.is_error
                    assert _parse_tool_error(cancel_again)["error"] == "ORDER_ALREADY_CANCELLED"

    anyio.run(_run)


def test_rest_endpoints_remain_intact_alongside_mcp(live_mcp_server):
    base_url, _, _ = live_mcp_server
    tok = _issue_eval_token(base_url, diet="jain", allergens=[], city="Mumbai", budget=400)
    with httpx2.Client(trust_env=False, timeout=5.0, headers={"Authorization": f"Bearer {tok}"}) as client:
        assert client.get(f"{base_url}/api/health").status_code == 200
        assert client.get(f"{base_url}/api/profile").json()["diet"] == "jain"
        assert client.get(f"{base_url}/api/restaurants").status_code == 200
