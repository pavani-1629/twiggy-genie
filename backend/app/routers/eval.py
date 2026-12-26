"""Competition evaluation token endpoint (exact required contract)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import create_eval_user

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
def issue_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Create a fresh isolated user with the supplied profile and return a Bearer JWT."""
    _, token = create_eval_user(
        db,
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        budget=payload.budget,
    )
    return EvalTokenResponse(token=token)
