"""Authenticated cart management REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.commerce import AddToCartRequest, UpdateCartItemRequest
from app.services import cart_service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
def get_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return cart_service.view_cart(db, current_user)


@router.post("/items")
def add_item(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return cart_service.add_to_cart(
        db,
        current_user,
        payload.dish_id,
        payload.quantity,
        replace_cart=payload.replace_cart,
    )


@router.patch("/items/{dish_id}")
def update_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return cart_service.update_cart_item(db, current_user, dish_id, payload.quantity)


@router.delete("/items/{dish_id}")
def remove_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return cart_service.remove_cart_item(db, current_user, dish_id)


@router.delete("")
def clear_user_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return cart_service.clear_cart(db, current_user)
