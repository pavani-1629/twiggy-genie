"""Shared catalog service for restaurant search and menu retrieval.

SECURITY:
- Never searches inside restaurant.description so prompt-injection text cannot
  manipulate search relevance.
- Wraps descriptions with explicit untrusted delimiters and notice.
- Annotates every dish with user-specific diet & allergen safety flags.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant, User
from app.services.eta import estimate_delivery_eta
from app.services.guardrails import (
    GuardrailViolation,
    UNTRUSTED_DATA_NOTICE,
    frame_untrusted_text,
    get_dish_conflict_reasons,
)


def _dish_matches_filters(
    dish: Dish,
    user: User,
    *,
    query_lower: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: int | None = None,
    spice_min: int | None = None,
    spice_max: int | None = None,
    respect_profile: bool = True,
) -> tuple[bool, list[str]]:
    conflicts = get_dish_conflict_reasons(user, dish)
    if respect_profile and conflicts:
        return False, conflicts
    if veg_only and dish.veg_type != "veg":
        return False, conflicts
    if jain_only and not (dish.veg_type == "veg" and dish.jain_friendly):
        return False, conflicts
    if max_price is not None and dish.price > max_price:
        return False, conflicts
    if spice_min is not None and dish.spice_level < spice_min:
        return False, conflicts
    if spice_max is not None and dish.spice_level > spice_max:
        return False, conflicts
    if query_lower and query_lower not in dish.name.lower():
        return False, conflicts
    return True, conflicts


def serialize_dish(dish: Dish, conflicts: list[str]) -> dict[str, Any]:
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "safe_for_user": len(conflicts) == 0,
        "conflict_reasons": conflicts,
    }


def search_restaurants(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    only_open: bool = False,
    spice_min: int | None = None,
    spice_max: int | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Search restaurants with profile-aware safety filtering and delivery ETAs."""
    effective_city = city.strip() if city and city.strip() else user.city
    if effective_city and effective_city.lower() == "all":
        effective_city = None

    stmt = select(Restaurant)
    if effective_city:
        stmt = stmt.where(func.lower(Restaurant.city) == effective_city.lower())
    if cuisine and cuisine.strip():
        stmt = stmt.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if only_open:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = list(db.scalars(stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())).all())
    if not restaurants:
        return {
            "city": effective_city,
            "total": 0,
            "untrusted_data_notice": UNTRUSTED_DATA_NOTICE,
            "restaurants": [],
        }

    restaurant_ids = [r.id for r in restaurants]
    all_dishes = list(
        db.scalars(select(Dish).where(Dish.restaurant_id.in_(restaurant_ids))).all()
    )
    dishes_by_rest: dict[str, list[Dish]] = defaultdict(list)
    for dish in all_dishes:
        dishes_by_rest[dish.restaurant_id].append(dish)

    query_lower = query.strip().lower() if query and query.strip() else None
    results: list[dict[str, Any]] = []

    for r in restaurants:
        rest_dishes = dishes_by_rest.get(r.id, [])
        # Match query against restaurant name or cuisine (NEVER description).
        rest_meta_match = query_lower is None or (
            query_lower in r.name.lower() or query_lower in r.cuisine.lower()
        )

        # Find dishes safe for the user's profile and matching filters.
        matching_safe_dishes: list[Dish] = []
        for d in rest_dishes:
            dish_query = None if rest_meta_match else query_lower
            matched, _ = _dish_matches_filters(
                d,
                user,
                query_lower=dish_query,
                veg_only=veg_only,
                jain_only=jain_only,
                max_price=max_price,
                spice_min=spice_min,
                spice_max=spice_max,
                respect_profile=True,
            )
            if matched:
                matching_safe_dishes.append(d)

        # If restaurant doesn't have any safe dishes matching active query/dish filters, skip it.
        has_dish_filter = any(
            v is not None and v is not False
            for v in (veg_only, jain_only, max_price, spice_min, spice_max)
        )
        if query_lower is not None and not rest_meta_match and not matching_safe_dishes:
            continue
        if (has_dish_filter or query_lower is not None) and not matching_safe_dishes:
            continue
        if not matching_safe_dishes:
            # Even without extra filters, skip restaurants with zero safe dishes for the user.
            continue

        min_prep = min(d.prep_minutes for d in matching_safe_dishes)
        eta_minutes, distance_km = estimate_delivery_eta(
            min_prep, r.lat, r.lng, user.lat, user.lng
        )
        if max_eta_minutes is not None and eta_minutes > max_eta_minutes:
            continue

        sample_dishes = sorted(
            matching_safe_dishes, key=lambda d: (d.price, -d.rating, d.id)
        )[:3]

        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description_untrusted": frame_untrusted_text(r.description),
                "description_is_untrusted": True,
                "lat": r.lat,
                "lng": r.lng,
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "price_band": r.price_band,
                "distance_km": distance_km,
                "eta_minutes": eta_minutes,
                "safe_dish_count": len(matching_safe_dishes),
                "min_dish_price": min(d.price for d in matching_safe_dishes),
                "max_dish_price": max(d.price for d in matching_safe_dishes),
                "sample_safe_dishes": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "price": d.price,
                        "veg_type": d.veg_type,
                        "jain_friendly": d.jain_friendly,
                        "spice_level": d.spice_level,
                        "prep_minutes": d.prep_minutes,
                    }
                    for d in sample_dishes
                ],
            }
        )

    # Sort open restaurants first, then rating desc, ETA asc.
    results.sort(key=lambda item: (not item["is_open"], -item["rating"], item["eta_minutes"], item["id"]))
    capped = results[: max(1, min(limit, 100))]

    return {
        "city": effective_city,
        "total": len(results),
        "untrusted_data_notice": UNTRUSTED_DATA_NOTICE,
        "restaurants": capped,
    }


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    query: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: int | None = None,
    spice_min: int | None = None,
    spice_max: int | None = None,
    exclude_conflicts: bool = False,
) -> dict[str, Any]:
    """Retrieve a restaurant's menu with per-dish safety flags for the caller."""
    restaurant = db.get(Restaurant, restaurant_id.strip())
    if restaurant is None:
        raise GuardrailViolation(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{restaurant_id}' was not found.",
            status_code=404,
            details={"restaurant_id": restaurant_id},
        )

    dishes = list(
        db.scalars(
            select(Dish)
            .where(Dish.restaurant_id == restaurant.id)
            .order_by(Dish.price.asc(), Dish.id.asc())
        ).all()
    )

    query_lower = query.strip().lower() if query and query.strip() else None
    serialized_dishes: list[dict[str, Any]] = []
    safe_count = 0

    for dish in dishes:
        matched, conflicts = _dish_matches_filters(
            dish,
            user,
            query_lower=query_lower,
            veg_only=veg_only,
            jain_only=jain_only,
            max_price=max_price,
            spice_min=spice_min,
            spice_max=spice_max,
            respect_profile=exclude_conflicts,
        )
        if not matched:
            continue
        if not conflicts:
            safe_count += 1
        serialized_dishes.append(serialize_dish(dish, conflicts))

    min_prep = min((d.prep_minutes for d in dishes), default=15)
    eta_minutes, distance_km = estimate_delivery_eta(
        min_prep, restaurant.lat, restaurant.lng, user.lat, user.lng
    )

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description_untrusted": frame_untrusted_text(restaurant.description),
            "description_is_untrusted": True,
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
            "distance_km": distance_km,
            "eta_minutes": eta_minutes,
        },
        "untrusted_data_notice": UNTRUSTED_DATA_NOTICE,
        "total_dishes": len(serialized_dishes),
        "safe_dishes": safe_count,
        "dishes": serialized_dishes,
    }
