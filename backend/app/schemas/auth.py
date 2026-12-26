"""Pydantic schemas for authentication, user profiles, and POST /api/eval/token."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from app.services.allergens import normalize_allergens, normalize_diet

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_allergens_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("allergens must be a list of strings.")
    cleaned_items: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError("Each allergen must be a non-empty string.")
        stripped = item.strip()
        if not stripped:
            raise ValueError("Each allergen must be a non-empty string.")
        cleaned_items.append(stripped)
    return normalize_allergens(cleaned_items)


def _validate_non_empty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _validate_optional_budget(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("budget must be a positive integer.")
    if value <= 0:
        raise ValueError("budget must be greater than 0.")
    return value


class EvalTokenRequest(BaseModel):
    """Exact competition contract for POST /api/eval/token."""

    model_config = ConfigDict(extra="forbid")

    diet: str
    allergens: list[str]
    city: str
    budget: StrictInt

    @field_validator("diet", mode="before")
    @classmethod
    def check_diet(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("diet must be one of: veg, jain, eggetarian, nonveg.")
        return normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def check_allergens(cls, value: Any) -> list[str]:
        return _validate_allergens_list(value)

    @field_validator("city", mode="before")
    @classmethod
    def check_city(cls, value: Any) -> str:
        return _validate_non_empty_str(value, "city")

    @field_validator("budget")
    @classmethod
    def check_budget(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("budget must be greater than 0.")
        return value


class EvalTokenResponse(BaseModel):
    """Exact competition response contract for POST /api/eval/token."""

    token: str


class SignupRequest(BaseModel):
    """User registration request."""

    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=6, max_length=72)
    name: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=64)
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    budget: StrictInt | None = None

    @field_validator("email", mode="before")
    @classmethod
    def check_email(cls, value: Any) -> str:
        cleaned = _validate_non_empty_str(value, "email").lower()
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned

    @field_validator("diet", mode="before")
    @classmethod
    def check_diet(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("diet must be one of: veg, jain, eggetarian, nonveg.")
        return normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def check_allergens(cls, value: Any) -> list[str]:
        return _validate_allergens_list(value)

    @field_validator("city", mode="before")
    @classmethod
    def check_city(cls, value: Any) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "city")

    @field_validator("budget", mode="before")
    @classmethod
    def check_budget(cls, value: Any) -> int | None:
        return _validate_optional_budget(value)


class LoginRequest(BaseModel):
    """Email/password login request."""

    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email", mode="before")
    @classmethod
    def check_email(cls, value: Any) -> str:
        cleaned = _validate_non_empty_str(value, "email").lower()
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class ProfileResponse(BaseModel):
    """Public profile representation (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None = None
    name: str | None = None
    city: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    diet: str
    allergens: list[str]
    budget: int | None = None
    is_eval_user: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_user(cls, user: Any) -> "ProfileResponse":
        return cls(
            id=user.id,
            email=user.email,
            name=user.name,
            city=user.city,
            address=user.address,
            lat=user.lat,
            lng=user.lng,
            diet=user.diet,
            allergens=list(user.allergens or []),
            budget=user.default_budget,
            is_eval_user=user.is_eval_user,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class ProfileUpdateRequest(BaseModel):
    """Partial update schema for PATCH /api/profile."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=64)
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    diet: str | None = None
    allergens: list[str] | None = None
    budget: StrictInt | None = None

    @field_validator("diet", mode="before")
    @classmethod
    def check_diet(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("diet must be one of: veg, jain, eggetarian, nonveg.")
        return normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def check_allergens(cls, value: Any) -> list[str] | None:
        if value is None:
            return None
        return _validate_allergens_list(value)

    @field_validator("city", mode="before")
    @classmethod
    def check_city(cls, value: Any) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_str(value, "city")

    @field_validator("budget", mode="before")
    @classmethod
    def check_budget(cls, value: Any) -> int | None:
        return _validate_optional_budget(value)

    @model_validator(mode="after")
    def reject_null_diet_or_allergens_if_explicitly_set(self) -> "ProfileUpdateRequest":
        if "diet" in self.model_fields_set and self.diet is None:
            raise ValueError("diet cannot be null.")
        if "allergens" in self.model_fields_set and self.allergens is None:
            raise ValueError("allergens cannot be null.")
        return self


class AuthResponse(BaseModel):
    """Response returned on successful signup or login."""

    token: str
    access_token: str
    token_type: str = "bearer"
    user: ProfileResponse
