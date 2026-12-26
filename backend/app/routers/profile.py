"""Authenticated user profile REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.auth import ProfileResponse, ProfileUpdateRequest
from app.services.auth_service import get_city_centroid

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileResponse)
def read_profile(current_user: User = Depends(get_current_user)) -> ProfileResponse:
    """Return the authenticated user's profile."""
    return ProfileResponse.from_user(current_user)


@router.patch("", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Update the authenticated user's mutable profile preferences."""
    fields_set = payload.model_fields_set

    if "name" in fields_set:
        current_user.name = payload.name.strip() if payload.name else None
    if "address" in fields_set:
        current_user.address = payload.address.strip() if payload.address else None
    if "diet" in fields_set and payload.diet is not None:
        current_user.diet = payload.diet
    if "allergens" in fields_set and payload.allergens is not None:
        current_user.allergens = payload.allergens
    if "budget" in fields_set:
        current_user.default_budget = payload.budget
    if "city" in fields_set:
        current_user.city = payload.city
        # Refresh default coordinates to the new city's centroid unless explicit coords are supplied.
        if payload.city and "lat" not in fields_set and "lng" not in fields_set:
            centroid_lat, centroid_lng = get_city_centroid(db, payload.city)
            if centroid_lat is not None and centroid_lng is not None:
                current_user.lat = centroid_lat
                current_user.lng = centroid_lng
    if "lat" in fields_set:
        current_user.lat = payload.lat
    if "lng" in fields_set:
        current_user.lng = payload.lng

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return ProfileResponse.from_user(current_user)
