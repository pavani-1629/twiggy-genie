"""Order lifecycle simulator (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database import get_session_factory
from app.models import Order, OrderStatusEvent
from app.services.order_service import ORDER_LIFECYCLE


def simulate_order_sync(
    db: Session,
    order_id: uuid.UUID,
    *,
    max_steps: int | None = None,
) -> list[str]:
    """Deterministically advance an order through remaining lifecycle states.

    Stops early if the order is CANCELLED or already DELIVERED.
    Returns the list of new statuses recorded.
    """
    transitioned: list[str] = []
    steps_taken = 0

    while max_steps is None or steps_taken < max_steps:
        order = db.get(Order, order_id)
        if order is None or order.status in ("CANCELLED", "DELIVERED"):
            break
        idx = ORDER_LIFECYCLE.index(order.status)
        prev_status = order.status
        next_status = ORDER_LIFECYCLE[idx + 1]
        now = datetime.now(timezone.utc)
        order.status = next_status
        order.updated_at = now
        db.add(
            OrderStatusEvent(
                order_id=order.id,
                from_status=prev_status,
                to_status=next_status,
                note=f"Simulator transitioned order to {next_status}.",
                occurred_at=now,
            )
        )
        db.commit()
        transitioned.append(next_status)
        steps_taken += 1

    return transitioned


async def run_order_simulation_task(order_id: uuid.UUID, step_seconds: float) -> None:
    """Background coroutine advancing an order across lifecycle states at fixed intervals."""
    session_factory = get_session_factory()
    for _ in range(len(ORDER_LIFECYCLE) - 1):
        await asyncio.sleep(max(0.1, step_seconds))
        with session_factory() as db:
            order = db.get(Order, order_id)
            if order is None or order.status in ("CANCELLED", "DELIVERED"):
                return
            simulate_order_sync(db, order_id, max_steps=1)
