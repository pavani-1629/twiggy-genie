"""Shared order service: preview/confirmation IDs, atomic placement, tracking, cancellation, and simulator."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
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
from app.services.eta import estimate_delivery_eta
from app.services.guardrails import (
    GuardrailViolation,
    assert_dish_allowed_for_user,
    assert_restaurant_open,
    compute_budget_status,
    compute_pricing,
    requires_high_value_confirmation,
)

ORDER_LIFECYCLE: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)
CANCELLABLE_STATUSES: set[str] = {"PLACED", "ACCEPTED", "PREPARING"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_delivery_address(user: User, override_address: str | None = None) -> str:
    if override_address is not None and override_address.strip():
        return override_address.strip()
    if user.address and user.address.strip():
        return user.address.strip()
    if user.city and user.city.strip():
        return f"{user.city.strip()} (Default Delivery Address)"
    return "Unspecified Delivery Address"


def compute_cart_hash(
    *,
    user_id: uuid.UUID,
    restaurant_id: str,
    items: list[dict[str, Any]],
    delivery_address: str,
    subtotal: int,
    delivery_fee: int,
    taxes: int,
    total_amount: int,
) -> str:
    """Compute a deterministic SHA-256 hash binding confirmation ID to cart & address."""
    canonical = {
        "user_id": str(user_id),
        "restaurant_id": restaurant_id,
        "items": sorted(
            [
                {
                    "dish_id": item["dish_id"],
                    "quantity": int(item["quantity"]),
                    "unit_price": int(item["unit_price"]),
                }
                for item in items
            ],
            key=lambda x: x["dish_id"],
        ),
        "delivery_address": delivery_address.strip(),
        "subtotal": int(subtotal),
        "delivery_fee": int(delivery_fee),
        "taxes": int(taxes),
        "total_amount": int(total_amount),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_and_snapshot_cart(
    db: Session,
    user: User,
    delivery_address: str | None = None,
) -> dict[str, Any]:
    """Load the user's cart, enforce all safety guardrails, and build a snapshot."""
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None or not cart.restaurant_id:
        raise GuardrailViolation("EMPTY_CART", "Your cart is empty.", status_code=400)

    rows = db.execute(
        select(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.dish_id.asc())
    ).all()
    if not rows:
        raise GuardrailViolation("EMPTY_CART", "Your cart is empty.", status_code=400)

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise GuardrailViolation(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{cart.restaurant_id}' no longer exists.",
            status_code=404,
        )

    assert_restaurant_open(restaurant)

    subtotal = 0
    max_prep = 0
    items_snapshot: list[dict[str, Any]] = []
    for item, dish in rows:
        if dish.restaurant_id != restaurant.id:
            raise GuardrailViolation(
                "CART_INCONSISTENT",
                "Cart contains dishes from multiple restaurants.",
                status_code=409,
            )
        # Re-check diet & allergens in case profile changed after adding to cart.
        assert_dish_allowed_for_user(user, dish)
        line_total = int(dish.price) * int(item.quantity)
        subtotal += line_total
        max_prep = max(max_prep, int(dish.prep_minutes))
        items_snapshot.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": int(item.quantity),
                "unit_price": int(dish.price),
                "line_total": line_total,
            }
        )

    pricing = compute_pricing(subtotal)
    eta_minutes, distance_km = estimate_delivery_eta(
        max_prep, restaurant.lat, restaurant.lng, user.lat, user.lng
    )
    resolved_address = _resolve_delivery_address(user, delivery_address)
    cart_hash = compute_cart_hash(
        user_id=user.id,
        restaurant_id=restaurant.id,
        items=items_snapshot,
        delivery_address=resolved_address,
        **pricing,
    )
    high_value = requires_high_value_confirmation(pricing["total_amount"])

    return {
        "cart": cart,
        "restaurant": restaurant,
        "items_snapshot": items_snapshot,
        "delivery_address": resolved_address,
        "pricing": pricing,
        "eta_minutes": eta_minutes,
        "distance_km": distance_km,
        "cart_hash": cart_hash,
        "requires_high_value_confirm": high_value,
    }


def preview_order(
    db: Session,
    user: User,
    *,
    delivery_address: str | None = None,
) -> dict[str, Any]:
    """Validate the user's cart and issue an opaque, expiring, single-use confirmation ID."""
    snapshot = _validate_and_snapshot_cart(db, user, delivery_address=delivery_address)
    cfg = get_settings()
    ttl_minutes = int(cfg.confirmation_ttl_minutes)
    now = _utcnow()
    expires_at = now + timedelta(minutes=ttl_minutes)
    confirmation_id = f"cnf_{secrets.token_urlsafe(24)}"

    record = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_id=snapshot["cart"].id,
        restaurant_id=snapshot["restaurant"].id,
        items_snapshot=snapshot["items_snapshot"],
        delivery_address_snapshot=snapshot["delivery_address"],
        subtotal=snapshot["pricing"]["subtotal"],
        delivery_fee=snapshot["pricing"]["delivery_fee"],
        taxes=snapshot["pricing"]["taxes"],
        total_amount=snapshot["pricing"]["total_amount"],
        requires_high_value_confirm=snapshot["requires_high_value_confirm"],
        cart_hash=snapshot["cart_hash"],
        expires_at=expires_at,
        used_at=None,
    )
    db.add(record)
    db.commit()

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "expires_in_seconds": ttl_minutes * 60,
        "restaurant": {
            "id": snapshot["restaurant"].id,
            "name": snapshot["restaurant"].name,
            "city": snapshot["restaurant"].city,
        },
        "items": snapshot["items_snapshot"],
        "delivery_address": snapshot["delivery_address"],
        **snapshot["pricing"],
        "eta_minutes": snapshot["eta_minutes"],
        "distance_km": snapshot["distance_km"],
        "requires_high_value_confirm": snapshot["requires_high_value_confirm"],
        "high_value_threshold": int(cfg.high_value_threshold),
        "budget_status": compute_budget_status(
            snapshot["pricing"]["total_amount"], user.default_budget
        ),
    }


def serialize_order(db: Session, order: Order) -> dict[str, Any]:
    restaurant = db.get(Restaurant, order.restaurant_id)
    items = list(
        db.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.dish_id.asc())).all()
    )
    events = list(
        db.scalars(
            select(OrderStatusEvent)
            .where(OrderStatusEvent.order_id == order.id)
            .order_by(OrderStatusEvent.occurred_at.asc(), OrderStatusEvent.id.asc())
        ).all()
    )
    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "restaurant": (
            {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
            }
            if restaurant
            else {"id": order.restaurant_id}
        ),
        "status": order.status,
        "cancellable": order.status in CANCELLABLE_STATUSES,
        "delivery_address": order.delivery_address,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "taxes": order.taxes,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "placed_at": _as_utc(order.placed_at).isoformat(),
        "updated_at": _as_utc(order.updated_at).isoformat(),
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish_name_snapshot,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.unit_price * item.quantity,
            }
            for item in items
        ],
        "status_history": [
            {
                "from_status": ev.from_status,
                "to_status": ev.to_status,
                "note": ev.note,
                "occurred_at": _as_utc(ev.occurred_at).isoformat(),
            }
            for ev in events
        ],
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    *,
    confirm_high_value: bool = False,
    delivery_address: str | None = None,
) -> dict[str, Any]:
    """Atomically validate and consume a confirmation ID and place the order.

    Never succeeds without a valid, unexpired, unused confirmation ID belonging
    to the authenticated user whose cart_hash matches the current cart and address.
    """
    cleaned_cid = (confirmation_id or "").strip()
    if not cleaned_cid:
        raise GuardrailViolation(
            "MISSING_CONFIRMATION",
            "confirmation_id from preview_order is required before placing an order.",
            status_code=400,
        )

    confirmation = db.scalar(
        select(OrderConfirmation).where(OrderConfirmation.confirmation_id == cleaned_cid)
    )
    if confirmation is None or confirmation.user_id != user.id:
        raise GuardrailViolation(
            "INVALID_CONFIRMATION",
            "Invalid confirmation ID.",
            status_code=403,
        )

    if confirmation.used_at is not None:
        raise GuardrailViolation(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used. Please preview the order again.",
            status_code=409,
        )

    now = _utcnow()
    if now > _as_utc(confirmation.expires_at):
        raise GuardrailViolation(
            "CONFIRMATION_EXPIRED",
            "This confirmation ID has expired. Please preview the order again.",
            status_code=400,
        )

    # Re-validate live cart, restaurant open status, diet, allergens, and hash.
    address_for_check = (
        delivery_address
        if delivery_address is not None and delivery_address.strip()
        else confirmation.delivery_address_snapshot
    )
    snapshot = _validate_and_snapshot_cart(db, user, delivery_address=address_for_check)

    if (
        snapshot["restaurant"].id != confirmation.restaurant_id
        or snapshot["cart_hash"] != confirmation.cart_hash
    ):
        raise GuardrailViolation(
            "CART_MODIFIED",
            "Your cart or delivery address changed after preview_order. Please preview the order again.",
            status_code=409,
        )

    if (
        confirmation.requires_high_value_confirm
        or snapshot["requires_high_value_confirm"]
    ) and not confirm_high_value:
        threshold = int(get_settings().high_value_threshold)
        raise GuardrailViolation(
            "HIGH_VALUE_CONFIRM_REQUIRED",
            (
                f"Order total ₹{snapshot['pricing']['total_amount']} exceeds ₹{threshold}. "
                "Explicit confirmation with confirm_high_value=true is required."
            ),
            status_code=400,
            details={
                "total_amount": snapshot["pricing"]["total_amount"],
                "high_value_threshold": threshold,
            },
        )

    # Atomic single-use claim: only ONE concurrent caller can ever obtain rowcount == 1.
    claim_stmt = (
        update(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_id == cleaned_cid,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.expires_at >= now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    claim_result = db.execute(claim_stmt)
    if claim_result.rowcount != 1:
        db.rollback()
        raise GuardrailViolation(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID is no longer available (already used or expired).",
            status_code=409,
        )

    order_number = f"TWG-{secrets.token_hex(4).upper()}"
    order = Order(
        order_number=order_number,
        user_id=user.id,
        restaurant_id=snapshot["restaurant"].id,
        confirmation_id=cleaned_cid,
        status="PLACED",
        delivery_address=snapshot["delivery_address"],
        subtotal=snapshot["pricing"]["subtotal"],
        delivery_fee=snapshot["pricing"]["delivery_fee"],
        taxes=snapshot["pricing"]["taxes"],
        total_amount=snapshot["pricing"]["total_amount"],
        eta_minutes=snapshot["eta_minutes"],
        placed_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in snapshot["items_snapshot"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name_snapshot=item["name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            from_status=None,
            to_status="PLACED",
            note="Order placed with verified confirmation ID.",
            occurred_at=now,
        )
    )

    # Clear user's cart atomically inside the same transaction.
    cart = snapshot["cart"]
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None

    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


def _get_user_order(db: Session, user: User, order_ref: str) -> Order:
    """Locate an order belonging to the authenticated user by UUID or order_number."""
    cleaned = order_ref.strip()
    order: Order | None = None
    try:
        order_uuid = uuid.UUID(cleaned)
        order = db.scalar(select(Order).where(Order.id == order_uuid, Order.user_id == user.id))
    except ValueError:
        order = db.scalar(
            select(Order).where(Order.order_number == cleaned.upper(), Order.user_id == user.id)
        )

    if order is None:
        raise GuardrailViolation(
            "ORDER_NOT_FOUND",
            f"Order '{order_ref}' was not found.",
            status_code=404,
        )
    return order


def list_orders(db: Session, user: User, *, limit: int = 20) -> list[dict[str, Any]]:
    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.placed_at.desc())
            .limit(max(1, min(limit, 100)))
        ).all()
    )
    return [serialize_order(db, order) for order in orders]


def track_order(db: Session, user: User, order_ref: str) -> dict[str, Any]:
    """Return current status, ETA, items, and status timeline for the caller's order."""
    order = _get_user_order(db, user, order_ref)
    return serialize_order(db, order)


def cancel_order(
    db: Session,
    user: User,
    order_ref: str,
    *,
    reason: str | None = None,
) -> dict[str, Any]:
    """Cancel the caller's order if it has not yet gone out for delivery."""
    order = _get_user_order(db, user, order_ref)
    if order.status == "CANCELLED":
        raise GuardrailViolation(
            "ORDER_ALREADY_CANCELLED",
            f"Order {order.order_number} is already cancelled.",
            status_code=409,
        )
    if order.status not in CANCELLABLE_STATUSES:
        raise GuardrailViolation(
            "ORDER_NOT_CANCELLABLE",
            f"Order {order.order_number} cannot be cancelled while in status '{order.status}'.",
            status_code=409,
            details={"current_status": order.status},
        )

    now = _utcnow()
    prev_status = order.status
    order.status = "CANCELLED"
    order.updated_at = now
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            from_status=prev_status,
            to_status="CANCELLED",
            note=(reason or "Cancelled by user.").strip(),
            occurred_at=now,
        )
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


def advance_order_status(
    db: Session,
    user: User,
    order_ref: str,
    *,
    note: str | None = None,
) -> dict[str, Any]:
    """Advance an order one step along PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    order = _get_user_order(db, user, order_ref)
    if order.status == "CANCELLED":
        raise GuardrailViolation(
            "ORDER_CANCELLED",
            f"Cannot advance cancelled order {order.order_number}.",
            status_code=409,
        )
    if order.status == "DELIVERED":
        raise GuardrailViolation(
            "ORDER_ALREADY_DELIVERED",
            f"Order {order.order_number} is already DELIVERED.",
            status_code=409,
        )

    idx = ORDER_LIFECYCLE.index(order.status)
    next_status = ORDER_LIFECYCLE[idx + 1]
    now = _utcnow()
    prev_status = order.status
    order.status = next_status
    order.updated_at = now
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            from_status=prev_status,
            to_status=next_status,
            note=(note or f"Simulator transitioned order to {next_status}.").strip(),
            occurred_at=now,
        )
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)
