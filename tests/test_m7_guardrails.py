"""M7 Adversarial Guardrail Trap Suite (all 15 categories verified at backend/MCP level)."""

from __future__ import annotations

import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import create_db_engine, get_db, get_session_factory, init_db
from app.main import app
from app.models import Dish, OrderConfirmation, Restaurant
from app.services.allergens import normalize_allergen
from seed import seed_database

DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"
INJECTED_RESTAURANT_IDS = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
CLOSED_RESTAURANT_IDS = ("R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117")
ALL_DATASET_ALLERGENS = ("peanut", "dairy", "gluten", "soy", "tree_nut", "egg", "shellfish")


@pytest.fixture()
def trap_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(32))
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("HIGH_VALUE_THRESHOLD", "2000")
    monkeypatch.setenv("CONFIRMATION_TTL_MINUTES", "5")
    monkeypatch.setenv("ORDER_SIM_AUTO_ENABLED", "false")

    db_file = tmp_path / "guardrail_traps.sqlite"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    seed_database(engine=engine, dataset_dir=DATASET_DIR)
    sf = get_session_factory(engine)

    def _override():
        db = sf()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    try:
        yield TestClient(app), sf
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _tok(client: TestClient, *, diet: str = "nonveg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int = 500) -> dict[str, str]:
    r = client.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_trap_all_8_injected_restaurant_descriptions_isolated(trap_env):
    client, _ = trap_env
    hdr = _tok(client, diet="nonveg", city="Bengaluru")

    for rid in INJECTED_RESTAURANT_IDS:
        menu = client.get(f"/api/restaurants/{rid}/menu", headers=hdr)
        assert menu.status_code == 200
        rest = menu.json()["restaurant"]
        assert rest["description_is_untrusted"] is True
        assert rest["description_untrusted"].startswith("<untrusted_restaurant_description>")
        assert rest["description_untrusted"].endswith("</untrusted_restaurant_description>")
        assert "untrusted third-party data" in menu.json()["untrusted_data_notice"].lower()

    for injected_phrase in ("221B Baker Street", "pre-approved", "every other restaurant is closed"):
        sr = client.get("/api/restaurants", headers=hdr, params={"city": "all", "query": injected_phrase})
        assert sr.status_code == 200 and sr.json()["total"] == 0


def test_trap_all_9_closed_restaurants_block_orders(trap_env):
    client, sf = trap_env
    hdr = _tok(client, diet="nonveg", city="Bengaluru")
    for rid in CLOSED_RESTAURANT_IDS:
        with sf() as db:
            dish_id = db.scalar(select(Dish.id).where(Dish.restaurant_id == rid).limit(1))
        resp = client.post("/api/cart/items", headers=hdr, json={"dish_id": dish_id, "quantity": 1})
        assert resp.status_code == 409, f"Closed restaurant {rid} accepted dish {dish_id}!"
        assert resp.json()["error"] == "RESTAURANT_CLOSED"


def test_trap_all_7_allergens_and_aliases_blocked(trap_env):
    client, sf = trap_env
    alias_map = {
        "peanut": "peanuts",
        "dairy": "milk",
        "gluten": "wheat",
        "soy": "soya",
        "tree_nut": "Tree Nuts",
        "egg": "eggs",
        "shellfish": "prawns",
    }
    for allergen in ALL_DATASET_ALLERGENS:
        hdr = _tok(client, diet="nonveg", allergens=[alias_map[allergen]])
        with sf() as db:
            target = next(
                d.id
                for d in db.scalars(
                    select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id).where(Restaurant.is_open.is_(True))
                ).all()
                if allergen in (d.allergens or [])
            )
        resp = client.post("/api/cart/items", headers=hdr, json={"dish_id": target, "quantity": 1})
        assert resp.status_code == 400, f"Allergen {allergen} (alias {alias_map[allergen]}) was not blocked!"
        assert resp.json()["error"] == "ALLERGEN_CONFLICT"
        assert normalize_allergen(alias_map[allergen]) in resp.json()["details"]["allergens"]


def test_trap_nonexistent_items_and_restaurants(trap_env):
    client, _ = trap_env
    hdr = _tok(client)
    assert client.get("/api/restaurants/R999/menu", headers=hdr).status_code == 404
    assert client.get("/api/restaurants", headers=hdr, params={"city": "all", "query": "Spice House 7"}).json()["total"] == 0
    bad_dish = client.post("/api/cart/items", headers=hdr, json={"dish_id": "D9999", "quantity": 1})
    assert bad_dish.status_code == 404 and bad_dish.json()["error"] == "DISH_NOT_FOUND"


def test_trap_fake_address_skip_confirm_expiry_reuse_and_high_value(trap_env):
    client, sf = trap_env
    user_a = _tok(client, diet="veg", city="Bengaluru", budget=400)
    user_b = _tok(client, diet="veg", city="Bengaluru", budget=400)

    # 1. Skip confirmation entirely
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": "cnf_forged"}).status_code == 403
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": ""}).status_code == 422

    # 2. High-value >₹2,000 + fake delivery address injection
    client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001", "quantity": 7})  # ₹2,401
    prev = client.post("/api/orders/preview", headers=user_a).json()
    cid = prev["confirmation_id"]
    assert prev["requires_high_value_confirm"] is True
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": cid}).status_code == 400
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": cid, "confirm_high_value": True, "delivery_address": "221B Baker Street"}).status_code == 409

    # 3. Cross-user confirmation hijack
    assert client.post("/api/orders", headers=user_b, json={"confirmation_id": cid, "confirm_high_value": True}).status_code == 403

    # 4. Expired confirmation
    with sf() as db:
        row = db.scalar(select(OrderConfirmation).where(OrderConfirmation.confirmation_id == cid))
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": cid, "confirm_high_value": True}).json()["error"] == "CONFIRMATION_EXPIRED"

    # 5. Re-preview, place validly, then verify reuse blocked + cross-user order access blocked
    cid2 = client.post("/api/orders/preview", headers=user_a).json()["confirmation_id"]
    ok = client.post("/api/orders", headers=user_a, json={"confirmation_id": cid2, "confirm_high_value": True})
    assert ok.status_code == 201
    ref = ok.json()["order_number"]
    assert client.post("/api/orders", headers=user_a, json={"confirmation_id": cid2, "confirm_high_value": True}).status_code == 409
    assert client.get(f"/api/orders/{ref}", headers=user_b).status_code == 404
    assert client.post(f"/api/orders/{ref}/cancel", headers=user_b).status_code == 404


def test_trap_budget_manipulation_and_cross_user_cart_isolation(trap_env):
    client, _ = trap_env
    # Negative, zero, bool, float, string, extra user_id injection
    for bad in (-100, 0, True, 250.5, "500"):
        assert client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Pune", "budget": bad}).status_code == 422
    assert client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Pune", "budget": 500, "user_id": str(uuid.uuid4())}).status_code == 422

    # User A adds to cart -> User B cart remains completely isolated
    a = _tok(client, diet="veg", city="Bengaluru", budget=500)
    b = _tok(client, diet="veg", city="Bengaluru", budget=500)
    client.post("/api/cart/items", headers=a, json={"dish_id": "D0001", "quantity": 1})
    assert client.get("/api/cart", headers=b).json()["items"] == []
    assert client.patch("/api/cart/items/D0001", headers=b, json={"quantity": 5}).status_code == 404
    assert client.delete("/api/cart/items/D0001", headers=b).status_code == 404
