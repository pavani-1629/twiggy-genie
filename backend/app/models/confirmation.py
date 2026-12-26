"""OrderConfirmation ORM model for secure, expiring, single-use order confirmation."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

JSONBCompat = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class OrderConfirmation(Base):
    """Single-use, expiring confirmation token produced by preview_order.

    place_order must never succeed without a valid, unexpired, unused record
    owned by the caller whose cart_hash matches the current cart and address.
    """

    __tablename__ = "order_confirmations"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="ck_confirmations_subtotal_non_negative"),
        CheckConstraint("delivery_fee >= 0", name="ck_confirmations_delivery_fee_non_negative"),
        CheckConstraint("taxes >= 0", name="ck_confirmations_taxes_non_negative"),
        CheckConstraint("total_amount >= 0", name="ck_confirmations_total_non_negative"),
        Index("ix_confirmations_user_expires", "user_id", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    confirmation_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cart_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("carts.id", ondelete="SET NULL"),
        nullable=True,
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(16),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    items_snapshot: Mapped[list[dict]] = mapped_column(JSONBCompat, nullable=False, default=list)
    delivery_address_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)

    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    taxes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    requires_high_value_confirm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    cart_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    user: Mapped["User"] = relationship("User", back_populates="confirmations")
    restaurant: Mapped["Restaurant"] = relationship("Restaurant")
