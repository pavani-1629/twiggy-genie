"""Restaurant ORM model."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Restaurant(Base):
    """Restaurant catalog record seeded from dataset/twiggy_genie_v1/restaurants.json.

    NOTE: `id` preserves the exact dataset ID (R001-R120).
    `description` is UNTRUSTED text and may contain prompt injections.
    `is_open` is the authoritative availability field.
    """

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("price_band BETWEEN 1 AND 3", name="ck_restaurants_price_band"),
        CheckConstraint("rating BETWEEN 0.0 AND 5.0", name="ck_restaurants_rating"),
        Index("ix_restaurants_city_cuisine_open", "city", "cuisine", "is_open"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    open_hours: Mapped[str] = mapped_column(String(32), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    price_band: Mapped[int] = mapped_column(Integer, nullable=False)

    dishes: Mapped[list["Dish"]] = relationship(
        "Dish", back_populates="restaurant", cascade="all, delete-orphan"
    )
