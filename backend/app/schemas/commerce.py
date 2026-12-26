"""Pydantic request schemas for M3 commerce REST endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt


class AddToCartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(min_length=1, max_length=16)
    quantity: StrictInt = Field(default=1, ge=1, le=50)
    replace_cart: StrictBool = False


class UpdateCartItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: StrictInt = Field(ge=0, le=50)


class PreviewOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_address: str | None = Field(default=None, max_length=500)


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(min_length=1, max_length=64)
    confirm_high_value: StrictBool = False
    delivery_address: str | None = Field(default=None, max_length=500)


class CancelOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=300)


class AdvanceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=300)
