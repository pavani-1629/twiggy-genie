"""Authentication REST endpoints: signup and login."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.auth import AuthResponse, LoginRequest, ProfileResponse, SignupRequest
from app.services.auth_service import (
    AuthenticationError,
    authenticate_user,
    create_access_token,
    create_registered_user,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Register a new user account and return a Bearer JWT."""
    try:
        user = create_registered_user(
            db,
            email=payload.email,
            password=payload.password,
            name=payload.name,
            city=payload.city,
            address=payload.address,
            lat=payload.lat,
            lng=payload.lng,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.budget,
        )
    except ValueError as exc:
        if str(exc) == "EMAIL_EXISTS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            ) from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    token = create_access_token(user.id, is_eval_user=False)
    return AuthResponse(
        token=token,
        access_token=token,
        token_type="bearer",
        user=ProfileResponse.from_user(user),
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    """Authenticate an existing user and return a Bearer JWT."""
    try:
        user = authenticate_user(db, email=payload.email, password=payload.password)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    token = create_access_token(user.id, is_eval_user=False)
    return AuthResponse(
        token=token,
        access_token=token,
        token_type="bearer",
        user=ProfileResponse.from_user(user),
    )
