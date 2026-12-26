"""Shared cart service enforcing user ownership, single-restaurant cart, and guardrails."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Cart, CartItem, Dish, Restaurant, User
from app.services.eta import estimate_delivery_eta
from app.services.guardrails import (
    GuardrailViolation,
    assert_dish_allowed_for_user,
    assert_restaurant_open,
    compute_budget_status,
    compute_pricing,
    get_dish_conflict_reasons,
    requires_high_value_confirmation,
)


def get_or_create_cart(db: Session, user: User) -> Cart:
    """Return the authenticated user's single active cart, creating it if absent."""
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=None)
        db.add(cart)
        db.flush()
    return cart


def _load_cart_items_with_dishes(db: Session, cart: Cart) -> list[tuple[CartItem, Dish]]:
    rows = db.execute(
        select(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.dish_id.asc())
    ).all()
    return [(row[0], row[1]) for row in rows]


def view_cart(db: Session, user: User) -> dict[str, Any]:
    """Return the caller's cart with pricing, ETA, budget status, and item safety."""
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        pricing = compute_pricing(0)
        return {
            "cart_id": None,
            "restaurant": None,
            "items": [],
            "item_count": 0,
            **pricing,
            "eta_minutes": None,
            "distance_km": None,
            "requires_high_value_confirm": False,
            "budget_status": compute_budget_status(0, user.default_budget),
            "has_safety_conflicts": False,
        }

    pairs = _load_cart_items_with_dishes(db, cart)
    if not pairs:
        if cart.restaurant_id is not None:
            cart.restaurant_id = None
            db.commit()
        pricing = compute_pricing(0)
        return {
            "cart_id": str(cart.id),
            "restaurant": None,
            "items": [],
            "item_count": 0,
            **pricing,
            "eta_minutes": None,
            "distance_km": None,
            "requires_high_value_confirm": False,
            "budget_status": compute_budget_status(0, user.default_budget),
            "has_safety_conflicts": False,
        }

    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    subtotal = 0
    total_qty = 0
    max_prep = 0
    has_conflicts = False
    serialized_items: list[dict[str, Any]] = []

    for item, dish in pairs:
        conflicts = get_dish_conflict_reasons(user, dish)
        if conflicts:
            has_conflicts = True
        line_total = int(dish.price) * int(item.quantity)
        subtotal += line_total
        total_qty += int(item.quantity)
        max_prep = max(max_prep, int(dish.prep_minutes))
        serialized_items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens or []),
                "quantity": item.quantity,
                "unit_price": dish.price,
                "line_total": line_total,
                "prep_minutes": dish.prep_minutes,
                "safe_for_user": len(conflicts) == 0,
                "conflict_reasons": conflicts,
            }
        )

    pricing = compute_pricing(subtotal)
    eta_minutes: int | None = None
    distance_km: float | None = None
    restaurant_summary: dict[str, Any] | None = None
    if restaurant is not None:
        eta_minutes, distance_km = estimate_delivery_eta(
            max_prep, restaurant.lat, restaurant.lng, user.lat, user.lng
        )
        restaurant_summary = {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "is_open": restaurant.is_open,
            "open_hours": restaurant.open_hours,
        }

    return {
        "cart_id": str(cart.id),
        "restaurant": restaurant_summary,
        "items": serialized_items,
        "item_count": total_qty,
        **pricing,
        "eta_minutes": eta_minutes,
        "distance_km": distance_km,
        "requires_high_value_confirm": requires_high_value_confirmation(pricing["total_amount"]),
        "budget_status": compute_budget_status(pricing["total_amount"], user.default_budget),
        "has_safety_conflicts": has_conflicts,
    }


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    *,
    replace_cart: bool = False,
) -> dict[str, Any]:
    """Validate guardrails in code and add a dish (by exact ID) to the caller's cart."""
    if quantity < 1:
        raise GuardrailViolation(
            "INVALID_QUANTITY",
            "Quantity must be at least 1.",
            status_code=400,
        )

    dish = db.get(Dish, dish_id.strip())
    if dish is None:
        raise GuardrailViolation(
            "DISH_NOT_FOUND",
            f"Dish '{dish_id}' was not found.",
            status_code=404,
            details={"dish_id": dish_id},
        )

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise GuardrailViolation(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{dish.restaurant_id}' for dish '{dish.id}' was not found.",
            status_code=404,
        )

    # Hard code-level guardrails
    assert_restaurant_open(restaurant)
    assert_dish_allowed_for_user(user, dish)

    cart = get_or_create_cart(db, user)
    existing_items = _load_cart_items_with_dishes(db, cart)

    if existing_items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        if not replace_cart:
            current_rest = db.get(Restaurant, cart.restaurant_id)
            current_name = current_rest.name if current_rest else cart.restaurant_id
            raise GuardrailViolation(
                "DIFFERENT_RESTAURANT",
                (
                    f"Your cart already contains items from '{current_name}' ({cart.restaurant_id}). "
                    f"Clear your cart or pass replace_cart=true to order from '{restaurant.name}' ({restaurant.id})."
                ),
                status_code=409,
                details={
                    "current_restaurant_id": cart.restaurant_id,
                    "requested_restaurant_id": restaurant.id,
                },
            )
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = restaurant.id
        db.flush()
    else:
        cart.restaurant_id = restaurant.id

    existing_item = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
    )
    if existing_item is None:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price_snapshot=dish.price,
            )
        )
    else:
        existing_item.quantity += quantity
        existing_item.unit_price_snapshot = dish.price

    db.commit()
    return view_cart(db, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict[str, Any]:
    """Set exact quantity for a dish in the caller's cart (quantity=0 removes it)."""
    if quantity < 0:
        raise GuardrailViolation(
            "INVALID_QUANTITY",
            "Quantity cannot be negative.",
            status_code=400,
        )

    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        raise GuardrailViolation(
            "CART_ITEM_NOT_FOUND",
            f"Dish '{dish_id}' is not in your cart.",
            status_code=404,
        )

    item = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id.strip())
    )
    if item is None:
        raise GuardrailViolation(
            "CART_ITEM_NOT_FOUND",
            f"Dish '{dish_id}' is not in your cart.",
            status_code=404,
        )

    if quantity == 0:
        db.delete(item)
        db.flush()
        remaining = db.scalar(select(CartItem.id).where(CartItem.cart_id == cart.id).limit(1))
        if remaining is None:
            cart.restaurant_id = None
        db.commit()
        return view_cart(db, user)

    dish = db.get(Dish, item.dish_id)
    if dish is None:
        raise GuardrailViolation("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.", status_code=404)
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise GuardrailViolation(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{dish.restaurant_id}' not found.",
            status_code=404,
        )

    assert_restaurant_open(restaurant)
    assert_dish_allowed_for_user(user, dish)

    item.quantity = quantity
    item.unit_price_snapshot = dish.price
    db.commit()
    return view_cart(db, user)


def remove_cart_item(db: Session, user: User, dish_id: str) -> dict[str, Any]:
    """Remove a dish from the caller's cart."""
    return update_cart_item(db, user, dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    """Remove all items from the caller's cart."""
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is not None:
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = None
        db.commit()
    return view_cart(db, user)
