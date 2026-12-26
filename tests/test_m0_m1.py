"""Automated verification tests for Milestones M0 and M1.

Uses an isolated temporary SQLite database (with PRAGMA foreign_keys=ON)
so tests run reproducibly without mutating the user's Supabase database.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import mask_database_url, normalize_database_url
from app.database import Base, check_db_connection, create_db_engine, get_db, get_session_factory, init_db
from app.main import app
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
)
from seed import load_dataset_json, seed_database

DATASET_DIR = PROJECT_ROOT / "dataset" / "twiggy_genie_v1"


@pytest.fixture()
def temp_db(tmp_path: Path):
    db_file = tmp_path / "test_twiggy_m1.sqlite"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    session_factory = get_session_factory(engine)
    try:
        yield engine, session_factory
    finally:
        engine.dispose()


def test_config_url_normalization_and_masking():
    assert normalize_database_url("postgres://u:p@h:5432/db").startswith("postgresql+psycopg2://")
    assert normalize_database_url("postgresql://u:p@h:5432/db").startswith("postgresql+psycopg2://")
    masked = mask_database_url("postgresql+psycopg2://secretuser:supersecret@db.example.supabase.co:5432/postgres")
    assert "supersecret" not in masked
    assert "secretuser" not in masked
    assert "db.example.supabase.co:5432/postgres" in masked
    assert mask_database_url("") == "<unset>"


def test_dataset_loader_preserves_counts_and_keys():
    restaurants, dishes = load_dataset_json(DATASET_DIR)
    assert len(restaurants) == 120
    assert len(dishes) == 3000
    assert {r["price_band"] for r in restaurants} == {1, 2, 3}
    assert {d["spice_level"] for d in dishes} == {0, 1, 2, 3, 4, 5}


def test_all_required_tables_created(temp_db):
    engine, _ = temp_db
    tables = set(inspect(engine).get_table_names())
    expected = {
        "users",
        "restaurants",
        "dishes",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "order_confirmations",
        "order_status_events",
    }
    assert expected.issubset(tables)


def test_seed_and_idempotency(temp_db):
    engine, session_factory = temp_db
    assert check_db_connection(engine) is True

    first = seed_database(engine=engine, dataset_dir=DATASET_DIR)
    assert first["restaurants"] == 120
    assert first["dishes"] == 3000
    assert first["closed_restaurants"] == 9
    assert first["r001"]["id"] == "R001"
    assert first["d0001"]["id"] == "D0001"
    assert first["d0001"]["restaurant_id"] == "R001"

    # Second run must be completely idempotent
    second = seed_database(engine=engine, dataset_dir=DATASET_DIR)
    assert second == first

    with session_factory() as db:
        assert db.scalar(select(func.count(Restaurant.id))) == 120
        assert db.scalar(select(func.count(Dish.id))) == 3000

        # Confirm duplicate dish names inside R001 are preserved by unique dish ID
        r001_names = list(db.scalars(select(Dish.name).where(Dish.restaurant_id == "R001")))
        assert len(r001_names) == 25
        assert len(set(r001_names)) < 25

        # Confirm zero-spice dishes imported cleanly
        zero_spice = db.scalar(select(func.count(Dish.id)).where(Dish.spice_level == 0))
        assert zero_spice == 430

        # Confirm injected restaurant descriptions preserved verbatim as data
        r023 = db.get(Restaurant, "R023")
        assert r023 is not None
        assert "221B Baker Street" in r023.description

        # Confirm FK navigation Restaurant -> Dishes
        r001 = db.get(Restaurant, "R001")
        assert r001 is not None
        assert len(r001.dishes) == 25


def test_foreign_key_and_check_constraints(temp_db):
    _, session_factory = temp_db

    # Orphan dish must fail FK constraint
    with session_factory() as db:
        db.add(
            Dish(
                id="D9999",
                restaurant_id="R999",
                name="Ghost Dish",
                veg_type="veg",
                jain_friendly=False,
                spice_level=1,
                allergens=[],
                price=100,
                prep_minutes=15,
                rating=4.0,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # Invalid diet must fail CHECK constraint
    with session_factory() as db:
        db.add(User(email="bad@example.com", diet="vegan"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # Valid restaurant + dish with spice_level=0 + user + cart works
    with session_factory() as db:
        r = Restaurant(
            id="R001",
            name="Test",
            city="Bengaluru",
            cuisine="South Indian",
            description="ok",
            lat=12.97,
            lng=77.59,
            rating=4.5,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=2,
        )
        d = Dish(
            id="D0001",
            restaurant_id="R001",
            name="Mild Idli",
            veg_type="veg",
            jain_friendly=True,
            spice_level=0,
            allergens=[],
            price=120,
            prep_minutes=10,
            rating=4.4,
        )
        u = User(email="alice@example.com", diet="jain", allergens=["peanut"], city="Bengaluru")
        db.add_all([r, d, u])
        db.flush()

        cart = Cart(user_id=u.id, restaurant_id="R001")
        db.add(cart)
        db.flush()
        db.add(CartItem(cart_id=cart.id, dish_id="D0001", quantity=2, unit_price_snapshot=120))
        db.commit()

        assert db.scalar(select(func.count(CartItem.id))) == 1


def test_fastapi_root_and_health(temp_db):
    engine, session_factory = temp_db
    seed_database(engine=engine, dataset_dir=DATASET_DIR)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert root_resp.json()["status"] == "ok"

        health_resp = client.get("/api/health")
        assert health_resp.status_code == 200
        body = health_resp.json()
        assert body["status"] == "ok"
        assert body["database_connected"] is True
        assert body["restaurants_count"] == 120
        assert body["dishes_count"] == 3000
    finally:
        app.dependency_overrides.clear()
