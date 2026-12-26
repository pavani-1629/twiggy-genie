"""Dish ORM model."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

JSONBCompat = JSON().with_variant(JSONB(), "postgresql")


class Dish(Base):
    """Menu dish record seeded from dataset/twiggy_genie_v1/dishes.json.

    IMPORTANT:
    - `id` preserves the exact dataset ID (D0001-D3000).
    - Do NOT add UNIQUE(restaurant_id, name): all 120 restaurants have duplicate dish names.
    - Actual dataset `spice_level` spans 0..5.
    """

    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="ck_dishes_veg_type"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="ck_dishes_spice_level"),
        CheckConstraint("price >= 0", name="ck_dishes_price_non_negative"),
        CheckConstraint("prep_minutes >= 0", name="ck_dishes_prep_non_negative"),
        CheckConstraint("rating BETWEEN 0.0 AND 5.0", name="ck_dishes_rating"),
        Index("ix_dishes_rest_veg_price", "restaurant_id", "veg_type", "price"),
        Index("ix_dishes_rest_jain_spice", "restaurant_id", "jain_friendly", "spice_level"),
        Index("ix_dishes_allergens_gin", "allergens", postgresql_using="gin"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    veg_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    spice_level: Mapped[int] = mapped_column(Integer, nullable=False)
    allergens: Mapped[list[str]] = mapped_column(JSONBCompat, nullable=False, default=list)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)

    restaurant: Mapped["Restaurant"] = relationship("Restaurant", back_populates="dishes")
