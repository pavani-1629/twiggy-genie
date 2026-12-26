"""Restaurant search and menu REST endpoints (authenticated)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.services import catalog_service

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("")
def search_restaurants(
    city: str | None = Query(default=None, description="Defaults to authenticated user's city. Pass 'all' for all cities."),
    cuisine: str | None = Query(default=None),
    query: str | None = Query(default=None, description="Matches restaurant name, cuisine, or dish name (never description)."),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    max_price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_eta_minutes: int | None = Query(default=None, gt=0),
    only_open: bool = Query(default=False),
    spice_min: int | None = Query(default=None, ge=0, le=5),
    spice_max: int | None = Query(default=None, ge=0, le=5),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return catalog_service.search_restaurants(
        db,
        current_user,
        city=city,
        cuisine=cuisine,
        query=query,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        only_open=only_open,
        spice_min=spice_min,
        spice_max=spice_max,
        limit=limit,
    )


@router.get("/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    query: str | None = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    max_price: int | None = Query(default=None, gt=0),
    spice_min: int | None = Query(default=None, ge=0, le=5),
    spice_max: int | None = Query(default=None, ge=0, le=5),
    exclude_conflicts: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return catalog_service.get_menu(
        db,
        current_user,
        restaurant_id,
        query=query,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        spice_min=spice_min,
        spice_max=spice_max,
        exclude_conflicts=exclude_conflicts,
    )
