"""Idempotent dataset seeder for Twiggy Genie (v1).

Reads restaurants.json (120) and dishes.json (3,000) from the read-only dataset
directory and upserts them preserving original IDs (R001-R120, D0001-D3000).

Usage:
    cd backend
    python seed.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

# Ensure `app` package is importable when executed directly.
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.database import check_db_connection, get_engine, get_session_factory, init_db
from app.models import Dish, Restaurant

EXPECTED_RESTAURANT_KEYS = {
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
}

EXPECTED_DISH_KEYS = {
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
}


def load_dataset_json(dataset_dir: Path) -> tuple[list[dict], list[dict]]:
    """Load and validate read-only restaurants.json and dishes.json."""
    restaurants_path = dataset_dir / "restaurants.json"
    dishes_path = dataset_dir / "dishes.json"

    if not restaurants_path.is_file():
        raise FileNotFoundError(f"Missing dataset file: {restaurants_path}")
    if not dishes_path.is_file():
        raise FileNotFoundError(f"Missing dataset file: {dishes_path}")

    restaurants_data = json.loads(restaurants_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dishes_path.read_text(encoding="utf-8"))

    if not isinstance(restaurants_data, list) or not isinstance(dishes_data, list):
        raise ValueError("Dataset JSON files must contain top-level arrays.")

    restaurant_ids: set[str] = set()
    for row in restaurants_data:
        missing = EXPECTED_RESTAURANT_KEYS - set(row.keys())
        if missing:
            raise ValueError(f"Restaurant {row.get('id')} missing keys: {sorted(missing)}")
        rid = str(row["id"])
        if rid in restaurant_ids:
            raise ValueError(f"Duplicate restaurant ID in dataset: {rid}")
        restaurant_ids.add(rid)

    dish_ids: set[str] = set()
    for row in dishes_data:
        missing = EXPECTED_DISH_KEYS - set(row.keys())
        if missing:
            raise ValueError(f"Dish {row.get('id')} missing keys: {sorted(missing)}")
        did = str(row["id"])
        if did in dish_ids:
            raise ValueError(f"Duplicate dish ID in dataset: {did}")
        if str(row["restaurant_id"]) not in restaurant_ids:
            raise ValueError(f"Dish {did} references unknown restaurant_id {row['restaurant_id']}")
        dish_ids.add(did)

    return restaurants_data, dishes_data


def seed_database(
    session: Session | None = None,
    *,
    engine: Engine | None = None,
    dataset_dir: Path | None = None,
) -> dict:
    """Idempotently import all restaurants and dishes into the database.

    Uses original IDs (R001-R120, D0001-D3000) via merge/upsert so repeated runs
    never duplicate records or fail on existing rows.
    """
    cfg = get_settings()
    resolved_dir = dataset_dir if dataset_dir is not None else cfg.resolved_dataset_dir()
    restaurants_data, dishes_data = load_dataset_json(resolved_dir)

    owns_session = session is None
    target_engine = engine if engine is not None else (get_engine() if owns_session else None)
    if target_engine is not None:
        init_db(target_engine)

    db = session if session is not None else get_session_factory(target_engine)()
    try:
        # Preload existing rows in two queries to avoid 3,120 round-trips on remote Postgres (Supabase).
        existing_restaurants = {
            r.id: r for r in db.scalars(select(Restaurant)).all()
        }
        for row in restaurants_data:
            existing = existing_restaurants.get(row["id"])
            if existing is None:
                db.add(
                    Restaurant(
                        id=row["id"],
                        name=row["name"],
                        city=row["city"],
                        cuisine=row["cuisine"],
                        description=row["description"],
                        lat=float(row["lat"]),
                        lng=float(row["lng"]),
                        rating=float(row["rating"]),
                        open_hours=row["open_hours"],
                        is_open=bool(row["is_open"]),
                        price_band=int(row["price_band"]),
                    )
                )
            else:
                existing.name = row["name"]
                existing.city = row["city"]
                existing.cuisine = row["cuisine"]
                existing.description = row["description"]
                existing.lat = float(row["lat"])
                existing.lng = float(row["lng"])
                existing.rating = float(row["rating"])
                existing.open_hours = row["open_hours"]
                existing.is_open = bool(row["is_open"])
                existing.price_band = int(row["price_band"])

        db.flush()

        # Preload existing dishes and upsert by original dish ID (never keyed by name).
        existing_dishes = {
            d.id: d for d in db.scalars(select(Dish)).all()
        }
        for row in dishes_data:
            allergens_normalized = [str(a).strip().lower() for a in row["allergens"]]
            existing = existing_dishes.get(row["id"])
            if existing is None:
                db.add(
                    Dish(
                        id=row["id"],
                        restaurant_id=row["restaurant_id"],
                        name=row["name"],
                        veg_type=row["veg_type"],
                        jain_friendly=bool(row["jain_friendly"]),
                        spice_level=int(row["spice_level"]),
                        allergens=allergens_normalized,
                        price=int(row["price"]),
                        prep_minutes=int(row["prep_minutes"]),
                        rating=float(row["rating"]),
                    )
                )
            else:
                existing.restaurant_id = row["restaurant_id"]
                existing.name = row["name"]
                existing.veg_type = row["veg_type"]
                existing.jain_friendly = bool(row["jain_friendly"])
                existing.spice_level = int(row["spice_level"])
                existing.allergens = allergens_normalized
                existing.price = int(row["price"])
                existing.prep_minutes = int(row["prep_minutes"])
                existing.rating = float(row["rating"])

        db.commit()

        # Verification summary
        restaurant_count = db.scalar(select(func.count(Restaurant.id))) or 0
        dish_count = db.scalar(select(func.count(Dish.id))) or 0
        closed_count = (
            db.scalar(select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(False))) or 0
        )
        r001 = db.get(Restaurant, "R001")
        d0001 = db.get(Dish, "D0001")

        return {
            "restaurants": restaurant_count,
            "dishes": dish_count,
            "closed_restaurants": closed_count,
            "r001": {"id": r001.id, "name": r001.name, "city": r001.city} if r001 else None,
            "d0001": (
                {
                    "id": d0001.id,
                    "restaurant_id": d0001.restaurant_id,
                    "name": d0001.name,
                    "price": d0001.price,
                }
                if d0001
                else None
            ),
        }
    except Exception:
        db.rollback()
        raise
    finally:
        if owns_session:
            db.close()


def main() -> int:
    cfg = get_settings()
    print(f"Database target: {cfg.masked_database_url()}")
    print(f"Dataset dir:     {cfg.resolved_dataset_dir()}")

    if not cfg.database_url:
        print(
            "ERROR: DATABASE_URL is not set. Copy backend/.env.example to backend/.env "
            "and configure your Supabase PostgreSQL connection string.",
            file=sys.stderr,
        )
        return 1

    engine = get_engine()
    if not check_db_connection(engine):
        print("ERROR: Database connection check failed.", file=sys.stderr)
        return 1

    summary = seed_database(engine=engine)
    print("Seed complete:")
    print(f"  Restaurants:        {summary['restaurants']}")
    print(f"  Closed restaurants: {summary['closed_restaurants']}")
    print(f"  Dishes:             {summary['dishes']}")
    print(f"  R001:               {summary['r001']}")
    print(f"  D0001:              {summary['d0001']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
