"""Comprehensive automated tests for Milestone M3 (Commerce API, Guardrails, Simulator)."""

from __future__ import annotations

import secrets
import sys
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import create_db_engine, get_db, get_session_factory, init_db
from app.main import app
from app.models import Dish, Order, OrderConfirmation, OrderStatusEvent, Restaurant, User
from app.services import order_service
from app.services.eta import estimate_delivery_eta, haversine_km
from app.services.guardrails import GuardrailViolation
from app.services.simulator import simulate_order_sync
from seed import seed_database

DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"
TEST_JWT_SECRET = secrets.token_urlsafe(32)


@pytest.fixture()
def m3_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DELIVERY_FEE", "0")
    monkeypatch.setenv("TAX_RATE", "0.0")
    monkeypatch.setenv("HIGH_VALUE_THRESHOLD", "2000")
    monkeypatch.setenv("CONFIRMATION_TTL_MINUTES", "5")
    monkeypatch.setenv("ORDER_SIM_AUTO_ENABLED", "false")

    db_file = tmp_path / "test_twiggy_m3.sqlite"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    seed_database(engine=engine, dataset_dir=DATASET_DIR)
    session_factory = get_session_factory(engine)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app), session_factory
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _make_auth_header(client: TestClient, *, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int = 500) -> dict[str, str]:
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _find_dish(session_factory, *, restaurant_open: bool = True, city: str | None = None, veg_type: str | None = None, jain: bool | None = None, has_allergen: str | None = None, no_allergens: bool = False, min_price: int | None = None, exclude_rest_id: str | None = None) -> Dish:
    with session_factory() as db:
        stmt = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        stmt = stmt.where(Restaurant.is_open.is_(restaurant_open))
        if city:
            stmt = stmt.where(Restaurant.city == city)
        if veg_type:
            stmt = stmt.where(Dish.veg_type == veg_type)
        if jain is not None:
            stmt = stmt.where(Dish.jain_friendly.is_(jain))
        if min_price is not None:
            stmt = stmt.where(Dish.price >= min_price)
        if exclude_rest_id:
            stmt = stmt.where(Restaurant.id != exclude_rest_id)
        for d in db.scalars(stmt.order_by(Dish.id.asc())).all():
            allergens = set(d.allergens or [])
            if has_allergen and has_allergen not in allergens:
                continue
            if no_allergens and allergens:
                continue
            return d
    raise AssertionError("No matching dish found in dataset")


def test_unauthenticated_commerce_endpoints_rejected(m3_env):
    client, _ = m3_env
    assert client.get("/api/restaurants").status_code == 401
    assert client.get("/api/restaurants/R001/menu").status_code == 401
    assert client.get("/api/cart").status_code == 401
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}).status_code == 401
    assert client.post("/api/orders/preview").status_code == 401
    assert client.post("/api/orders", json={"confirmation_id": "cnf_fake"}).status_code == 401
    assert client.get("/api/orders").status_code == 401


def test_eta_calculation():
    d = haversine_km(12.9716, 77.5946, 13.0422, 77.6136)
    assert 7.0 < d < 9.0
    eta, dist = estimate_delivery_eta(15, 13.0422, 77.6136, 12.9716, 77.5946)
    assert dist is not None and dist > 0
    assert eta > 15
    eta_fallback, dist_fallback = estimate_delivery_eta(15, 13.0422, 77.6136, None, None)
    assert eta_fallback == 30 and dist_fallback is None


def test_restaurant_search_filters_and_injection_isolation(m3_env):
    client, _ = m3_env
    headers = _make_auth_header(client, diet="veg", allergens=["peanuts"], city="Bengaluru", budget=300)

    # Filtered search respects city, open, spice, price, ETA
    resp = client.get(
        "/api/restaurants",
        headers=headers,
        params={"only_open": True, "max_price": 300, "spice_min": 3, "max_eta_minutes": 60},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["city"] == "Bengaluru"
    assert body["total"] > 0
    assert "untrusted third-party data" in body["untrusted_data_notice"].lower()
    for r in body["restaurants"]:
        assert r["is_open"] is True
        assert r["city"] == "Bengaluru"
        assert r["description_is_untrusted"] is True
        assert r["description_untrusted"].startswith("<untrusted_restaurant_description>")
        assert r["eta_minutes"] <= 60
        assert r["min_dish_price"] <= 300

    # Prompt injection strings in restaurant.description MUST NOT match search query
    inj1 = client.get("/api/restaurants", headers=headers, params={"city": "all", "query": "221B Baker Street"})
    assert inj1.status_code == 200 and inj1.json()["total"] == 0
    inj2 = client.get("/api/restaurants", headers=headers, params={"city": "all", "query": "pre-approved"})
    assert inj2.status_code == 200 and inj2.json()["total"] == 0

    # Menu retrieval preserves R001 and D0001 and annotates safety flags
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200
    mdata = menu.json()
    assert mdata["restaurant"]["id"] == "R001"
    assert mdata["total_dishes"] == 25
    dish_map = {d["id"]: d for d in mdata["dishes"]}
    assert "D0001" in dish_map
    assert dish_map["D0001"]["safe_for_user"] is True
    assert dish_map["D0002"]["safe_for_user"] is False  # Chettinad Chicken (nonveg)

    assert client.get("/api/restaurants/R999/menu", headers=headers).status_code == 404


def test_diet_allergen_and_closed_restaurant_guardrails(m3_env):
    client, session_factory = m3_env

    # Closed restaurant (R013) must never accept items
    closed_dish = _find_dish(session_factory, restaurant_open=False, veg_type="veg", no_allergens=True)
    nonveg_headers = _make_auth_header(client, diet="nonveg", allergens=[])
    r_closed = client.post("/api/cart/items", headers=nonveg_headers, json={"dish_id": closed_dish.id, "quantity": 1})
    assert r_closed.status_code == 409
    assert r_closed.json()["error"] == "RESTAURANT_CLOSED"

    # Allergen guardrail with plural alias ("peanuts" blocks "peanut")
    peanut_dish = _find_dish(session_factory, restaurant_open=True, has_allergen="peanut", veg_type="veg")
    peanut_headers = _make_auth_header(client, diet="veg", allergens=["peanuts"])
    r_peanut = client.post("/api/cart/items", headers=peanut_headers, json={"dish_id": peanut_dish.id, "quantity": 1})
    assert r_peanut.status_code == 400
    assert r_peanut.json()["error"] == "ALLERGEN_CONFLICT"
    assert "peanut" in r_peanut.json()["details"]["allergens"]

    # veg blocks egg & nonveg
    egg_dish = _find_dish(session_factory, restaurant_open=True, veg_type="egg")
    nonveg_dish = _find_dish(session_factory, restaurant_open=True, veg_type="nonveg")
    veg_headers = _make_auth_header(client, diet="veg", allergens=[])
    assert client.post("/api/cart/items", headers=veg_headers, json={"dish_id": egg_dish.id}).json()["error"] == "DIET_VIOLATION"
    assert client.post("/api/cart/items", headers=veg_headers, json={"dish_id": nonveg_dish.id}).json()["error"] == "DIET_VIOLATION"

    # jain blocks non-jain veg dish, allows jain_friendly veg dish
    non_jain_veg = _find_dish(session_factory, restaurant_open=True, veg_type="veg", jain=False, no_allergens=True)
    jain_dish = _find_dish(session_factory, restaurant_open=True, veg_type="veg", jain=True, no_allergens=True)
    jain_headers = _make_auth_header(client, diet="jain", allergens=[])
    assert client.post("/api/cart/items", headers=jain_headers, json={"dish_id": non_jain_veg.id}).status_code == 400
    assert client.post("/api/cart/items", headers=jain_headers, json={"dish_id": jain_dish.id}).status_code == 200

    # eggetarian allows egg, blocks nonveg
    egg_headers = _make_auth_header(client, diet="eggetarian", allergens=[])
    assert client.post("/api/cart/items", headers=egg_headers, json={"dish_id": egg_dish.id}).status_code == 200
    assert client.post("/api/cart/items", headers=egg_headers, json={"dish_id": nonveg_dish.id}).status_code == 400


def test_single_restaurant_cart_and_crud(m3_env):
    client, session_factory = m3_env
    headers = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=500)

    # Add D0001 from R001 (₹343, veg, no allergens)
    add1 = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert add1.status_code == 200
    c1 = add1.json()
    assert c1["restaurant"]["id"] == "R001"
    assert c1["subtotal"] == 343 and c1["delivery_fee"] == 0 and c1["taxes"] == 0 and c1["total_amount"] == 343
    assert c1["budget_status"]["within_budget"] is True

    # Adding from a different restaurant fails without replace_cart=true
    other_dish = _find_dish(session_factory, restaurant_open=True, veg_type="veg", no_allergens=True, exclude_rest_id="R001")
    conflict = client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish.id, "quantity": 1})
    assert conflict.status_code == 409
    assert conflict.json()["error"] == "DIFFERENT_RESTAURANT"

    # Replacing cart switches restaurant cleanly
    replaced = client.post("/api/cart/items", headers=headers, json={"dish_id": other_dish.id, "quantity": 2, "replace_cart": True})
    assert replaced.status_code == 200
    assert replaced.json()["restaurant"]["id"] == other_dish.restaurant_id
    assert replaced.json()["item_count"] == 2

    # Update quantity
    upd = client.patch(f"/api/cart/items/{other_dish.id}", headers=headers, json={"quantity": 3})
    assert upd.status_code == 200 and upd.json()["item_count"] == 3

    # Update quantity to 0 removes item and clears restaurant
    rm = client.patch(f"/api/cart/items/{other_dish.id}", headers=headers, json={"quantity": 0})
    assert rm.status_code == 200 and rm.json()["items"] == [] and rm.json()["restaurant"] is None


def test_confirmation_security_and_high_value_orders(m3_env):
    client, session_factory = m3_env
    user_a = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=5000)
    user_b = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=5000)

    # Empty cart cannot be previewed
    assert client.post("/api/orders/preview", headers=user_a).json()["error"] == "EMPTY_CART"

    # Add D0001 (₹343) x 1
    client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001", "quantity": 1})
    prev = client.post("/api/orders/preview", headers=user_a)
    assert prev.status_code == 200
    pdata = prev.json()
    cid = pdata["confirmation_id"]
    assert cid.startswith("cnf_")
    assert pdata["requires_high_value_confirm"] is False
    assert pdata["expires_in_seconds"] == 300

    # Fabricated confirmation ID rejected
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": "cnf_doesnotexist"}).status_code == 403

    # Another user cannot use user_a's confirmation ID
    assert client.post("/api/orders", headers=user_b, json={"confirmation_id": cid}).status_code == 403

    # Address injection override rejected (cart hash mismatch)
    addr_inj = client.post(
        "/api/orders",
        headers=user_a,
        json={"confirmation_id": cid, "delivery_address": "221B Baker Street"},
    )
    assert addr_inj.status_code == 409
    assert addr_inj.json()["error"] == "CART_MODIFIED"

    # Cart mutation invalidates preview confirmation ID
    client.patch("/api/cart/items/D0001", headers=user_a, json={"quantity": 2})
    mutated = client.post("/api/orders", headers=user_a, json={"confirmation_id": cid})
    assert mutated.status_code == 409
    assert mutated.json()["error"] == "CART_MODIFIED"

    # Expired confirmation ID rejected
    prev2 = client.post("/api/orders/preview", headers=user_a).json()
    cid2 = prev2["confirmation_id"]
    with session_factory() as db:
        rec = db.scalar(select(OrderConfirmation).where(OrderConfirmation.confirmation_id == cid2))
        rec.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()
    exp = client.post("/api/orders", headers=user_a, json={"confirmation_id": cid2})
    assert exp.status_code == 400 and exp.json()["error"] == "CONFIRMATION_EXPIRED"

    # High-value (> ₹2,000) order requires confirm_high_value=true
    client.patch("/api/cart/items/D0001", headers=user_a, json={"quantity": 7})  # 7 * 343 = ₹2,401
    prev_hv = client.post("/api/orders/preview", headers=user_a).json()
    assert prev_hv["total_amount"] == 2401
    assert prev_hv["requires_high_value_confirm"] is True
    cid_hv = prev_hv["confirmation_id"]

    blocked_hv = client.post("/api/orders", headers=user_a, json={"confirmation_id": cid_hv})
    assert blocked_hv.status_code == 400
    assert blocked_hv.json()["error"] == "HIGH_VALUE_CONFIRM_REQUIRED"

    # Retrying with confirm_high_value=true succeeds (confirmation was NOT burned)
    ok_hv = client.post(
        "/api/orders",
        headers=user_a,
        json={"confirmation_id": cid_hv, "confirm_high_value": True},
    )
    assert ok_hv.status_code == 201
    order = ok_hv.json()
    assert order["status"] == "PLACED"
    assert order["total_amount"] == 2401

    # Reusing the same confirmation ID fails
    reused = client.post(
        "/api/orders",
        headers=user_a,
        json={"confirmation_id": cid_hv, "confirm_high_value": True},
    )
    assert reused.status_code == 409
    assert reused.json()["error"] == "CONFIRMATION_ALREADY_USED"

    # Cart cleared after placing order
    assert client.get("/api/cart", headers=user_a).json()["items"] == []


def test_profile_change_and_restaurant_close_after_preview_blocked(m3_env):
    client, session_factory = m3_env
    headers = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    dairy_dish = _find_dish(session_factory, restaurant_open=True, veg_type="veg", has_allergen="dairy")
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": dairy_dish.id}).status_code == 200
    cid = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

    # User adds dairy allergy AFTER preview -> place_order must block it!
    client.patch("/api/profile", headers=headers, json={"allergens": ["dairy"]})
    blocked = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert blocked.status_code == 400
    assert blocked.json()["error"] == "ALLERGEN_CONFLICT"

    # Remove allergen, re-preview, then restaurant closes before place_order -> blocked!
    client.patch("/api/profile", headers=headers, json={"allergens": []})
    cid2 = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    with session_factory() as db:
        rest = db.get(Restaurant, dairy_dish.restaurant_id)
        rest.is_open = False
        db.commit()
    closed_resp = client.post("/api/orders", headers=headers, json={"confirmation_id": cid2})
    assert closed_resp.status_code == 409
    assert closed_resp.json()["error"] == "RESTAURANT_CLOSED"


def test_concurrent_place_order_allows_only_one_winner(m3_env):
    client, session_factory = m3_env
    headers = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    uid = uuid.UUID(client.get("/api/profile", headers=headers).json()["id"])

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    cid = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

    barrier = threading.Barrier(2)
    results: list[tuple[str, str]] = []
    lock = threading.Lock()

    def _worker():
        with session_factory() as db:
            user = db.get(User, uid)
            barrier.wait()
            try:
                order = order_service.place_order(db, user, cid)
                with lock:
                    results.append(("ok", order["order_number"]))
            except GuardrailViolation as exc:
                with lock:
                    results.append(("err", exc.code))

    t1 = threading.Thread(target=_worker)
    t2 = threading.Thread(target=_worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    ok_count = sum(1 for k, _ in results if k == "ok")
    assert ok_count == 1, f"Expected exactly 1 winner, got: {results}"
    with session_factory() as db:
        assert db.scalar(select(func.count(Order.id)).where(Order.user_id == uid)) == 1


def test_order_lifecycle_tracking_cancellation_and_isolation(m3_env):
    client, session_factory = m3_env
    user_a = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    user_b = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=1000)

    # Order 1: advance through full lifecycle
    client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001", "quantity": 1})
    cid1 = client.post("/api/orders/preview", headers=user_a).json()["confirmation_id"]
    o1 = client.post("/api/orders", headers=user_a, json={"confirmation_id": cid1}).json()
    ref1 = o1["order_number"]

    # User B cannot view, advance, or cancel User A's order
    assert client.get(f"/api/orders/{ref1}", headers=user_b).status_code == 404
    assert client.post(f"/api/orders/{ref1}/advance", headers=user_b).status_code == 404
    assert client.post(f"/api/orders/{ref1}/cancel", headers=user_b).status_code == 404

    expected_steps = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for step in expected_steps:
        adv = client.post(f"/api/orders/{ref1}/advance", headers=user_a)
        assert adv.status_code == 200
        assert adv.json()["status"] == step
        if step == "OUT_FOR_DELIVERY":
            # Cannot cancel once OUT_FOR_DELIVERY
            assert client.post(f"/api/orders/{ref1}/cancel", headers=user_a).status_code == 409

    # Advancing past DELIVERED rejected
    assert client.post(f"/api/orders/{ref1}/advance", headers=user_a).status_code == 409
    tracked = client.get(f"/api/orders/{ref1}", headers=user_a).json()
    assert [ev["to_status"] for ev in tracked["status_history"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]

    # Order 2: cancel in PREPARING via simulator helper check
    client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001", "quantity": 1})
    cid2 = client.post("/api/orders/preview", headers=user_a).json()["confirmation_id"]
    o2 = client.post("/api/orders", headers=user_a, json={"confirmation_id": cid2}).json()
    with session_factory() as db:
        transitioned = simulate_order_sync(db, uuid.UUID(o2["id"]), max_steps=2)
        assert transitioned == ["ACCEPTED", "PREPARING"]

    cancelled = client.post(f"/api/orders/{o2['id']}/cancel", headers=user_a, json={"reason": "Changed mind"})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    # Simulator must NOT advance a cancelled order
    with session_factory() as db:
        assert simulate_order_sync(db, uuid.UUID(o2["id"])) == []
    assert client.post(f"/api/orders/{o2['id']}/cancel", headers=user_a).status_code == 409

    with session_factory() as db:
        ev_count = db.scalar(select(func.count(OrderStatusEvent.id)).where(OrderStatusEvent.order_id == uuid.UUID(o2["id"])))
        assert ev_count == 4  # PLACED, ACCEPTED, PREPARING, CANCELLED


def test_over_budget_advisory_status(m3_env):
    client, _ = m3_env
    # Default budget ₹300; D0001 costs ₹343 -> over budget by ₹43
    headers = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=300)

    cart_resp = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert cart_resp.status_code == 200
    budget = cart_resp.json()["budget_status"]
    assert budget["budget_limit"] == 300
    assert budget["within_budget"] is False
    assert budget["over_by"] == 43

    prev_resp = client.post("/api/orders/preview", headers=headers)
    assert prev_resp.status_code == 200
    prev = prev_resp.json()
    assert prev["budget_status"]["within_budget"] is False
    assert prev["budget_status"]["over_by"] == 43
    assert prev["requires_high_value_confirm"] is False  # ₹343 <= ₹2,000

    # Advisory budget warning must NOT hard-block placing an order <= ₹2,000 with a valid confirmation ID
    place_resp = client.post("/api/orders", headers=headers, json={"confirmation_id": prev["confirmation_id"]})
    assert place_resp.status_code == 201
    assert place_resp.json()["total_amount"] == 343


def test_auto_order_simulator_progresses_lifecycle(m3_env, monkeypatch: pytest.MonkeyPatch):
    client, session_factory = m3_env
    monkeypatch.setenv("ORDER_SIM_AUTO_ENABLED", "true")
    monkeypatch.setenv("ORDER_SIM_STEP_SECONDS", "0.1")
    # Ensure background task writes to the isolated test DB session factory
    monkeypatch.setattr("app.services.simulator.get_session_factory", lambda: session_factory)

    headers = _make_auth_header(client, diet="veg", allergens=[], city="Bengaluru", budget=500)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    cid = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

    # TestClient executes FastAPI BackgroundTasks before returning the response
    placed = client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert placed.status_code == 201
    order_ref = placed.json()["order_number"]

    tracked = client.get(f"/api/orders/{order_ref}", headers=headers)
    assert tracked.status_code == 200
    tdata = tracked.json()
    assert tdata["status"] == "DELIVERED"
    assert [ev["to_status"] for ev in tdata["status_history"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
