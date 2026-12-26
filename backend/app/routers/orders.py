"""Authenticated order preview, placement, tracking, cancellation, and simulator endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.commerce import (
    AdvanceOrderRequest,
    CancelOrderRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
)
from app.services import order_service
from app.services.simulator import run_order_simulation_task

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview_user_order(
    payload: PreviewOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    address = payload.delivery_address if payload else None
    return order_service.preview_order(db, current_user, delivery_address=address)


@router.post("", status_code=status.HTTP_201_CREATED)
def place_user_order(
    payload: PlaceOrderRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    order = order_service.place_order(
        db,
        current_user,
        payload.confirmation_id,
        confirm_high_value=payload.confirm_high_value,
        delivery_address=payload.delivery_address,
    )
    cfg = get_settings()
    if cfg.order_sim_auto_enabled:
        background_tasks.add_task(
            run_order_simulation_task,
            uuid.UUID(order["id"]),
            cfg.order_sim_step_seconds,
        )
    return order


@router.get("")
def list_user_orders(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    orders = order_service.list_orders(db, current_user, limit=limit)
    return {"total": len(orders), "orders": orders}


@router.get("/{order_ref}")
def track_user_order(
    order_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return order_service.track_order(db, current_user, order_ref)


@router.post("/{order_ref}/cancel")
def cancel_user_order(
    order_ref: str,
    payload: CancelOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    reason = payload.reason if payload else None
    return order_service.cancel_order(db, current_user, order_ref, reason=reason)


@router.post("/{order_ref}/advance")
def advance_user_order(
    order_ref: str,
    payload: AdvanceOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    note = payload.note if payload else None
    return order_service.advance_order_status(db, current_user, order_ref, note=note)
