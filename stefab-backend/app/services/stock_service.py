"""Row-locked stock changes and the append-only movement ledger.

All machine/component stock writes go through this module so that:
- the parent item row is locked first (SELECT ... FOR UPDATE), serialising concurrent
  writers per item and preventing lost updates / negative stock,
- every change produces exactly one StockMovement row inside the caller's transaction,
- cross-branch transfers write a paired transfer_out + transfer_in atomically.
"""

import uuid
from datetime import date
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Component, ComponentStock, InventoryLevel, StockMovement
from app.models.machine import Machine
from app.models.user import User
from app.utils.time import utcnow

ITEM_TYPES = ("machine", "component")


class StockError(Exception):
    """Base class for stock rule violations (mapped to HTTP 4xx by routers)."""


class UnknownItemError(StockError):
    pass


class InsufficientStockError(StockError):
    pass


class InvalidStockChangeError(StockError):
    pass


def _models(item_type: str):
    if item_type == "machine":
        return Machine, InventoryLevel
    if item_type == "component":
        return Component, ComponentStock
    raise UnknownItemError(f"Unknown item_type '{item_type}'.")


def _snapshot_filters(item_type: str, item_id: int, branch_id: int):
    if item_type == "machine":
        return (
            InventoryLevel.machine_id == item_id,
            InventoryLevel.branch_id == branch_id,
        )
    return (
        ComponentStock.component_id == item_id,
        ComponentStock.branch_id == branch_id,
    )


def lock_item(db: Session, item_type: str, item_id: int) -> None:
    """Take a row lock on the catalogue item, serialising stock writes for it."""
    model, _ = _models(item_type)
    found = db.execute(
        select(model.id).where(model.id == item_id).with_for_update()
    ).first()
    if found is None:
        raise UnknownItemError(f"{item_type.capitalize()} {item_id} not found.")


def _latest_snapshot(db: Session, item_type: str, item_id: int, branch_id: int):
    snap_model = InventoryLevel if item_type == "machine" else ComponentStock
    return (
        db.query(snap_model)
        .filter(*_snapshot_filters(item_type, item_id, branch_id))
        .order_by(snap_model.as_of_date.desc(), snap_model.id.desc())
        .first()
    )


def today_snapshot(
    db: Session, item_type: str, item_id: int, branch_id: int, *, lock: bool = True
):
    """Today's snapshot for a branch, optionally locked for update."""
    snap_model = InventoryLevel if item_type == "machine" else ComponentStock
    query = db.query(snap_model).filter(
        *_snapshot_filters(item_type, item_id, branch_id),
        snap_model.as_of_date == date.today(),
    )
    if lock:
        query = query.with_for_update()
    return query.order_by(snap_model.id.desc()).first()


def ensure_today_snapshot(db: Session, item_type: str, item_id: int, branch_id: int):
    """Return today's locked snapshot, creating it from the newest known baseline."""
    snapshot = today_snapshot(db, item_type, item_id, branch_id, lock=True)
    if snapshot is not None:
        return snapshot

    previous = _latest_snapshot(db, item_type, item_id, branch_id)

    if item_type == "machine":
        snapshot = InventoryLevel(
            machine_id=item_id,
            branch_id=branch_id,
            current_stock=previous.current_stock if previous else 0,
            in_production=previous.in_production if previous else 0,
            safety_stock=previous.safety_stock if previous else 5,
            as_of_date=date.today(),
        )
    else:
        snapshot = ComponentStock(
            component_id=item_id,
            branch_id=branch_id,
            current_stock=previous.current_stock if previous else 0,
            as_of_date=date.today(),
        )
    db.add(snapshot)
    db.flush()
    return snapshot


def record_movement(
    db: Session,
    *,
    branch_id: int,
    item_type: str,
    item_id: int,
    movement_type: str,
    quantity_before: int,
    quantity_after: int,
    user: Optional[User] = None,
    reason: Optional[str] = None,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None,
    related_branch_id: Optional[int] = None,
    performed_by_name: Optional[str] = None,
) -> StockMovement:
    movement = StockMovement(
        branch_id=branch_id,
        item_type=item_type,
        item_id=item_id,
        movement_type=movement_type,
        quantity_delta=quantity_after - quantity_before,
        quantity_before=quantity_before,
        quantity_after=quantity_after,
        reference_type=reference_type,
        reference_id=reference_id,
        related_branch_id=related_branch_id,
        reason=reason,
        performed_by_user_id=user.id if user is not None else None,
        performed_by_email=user.email if user is not None else None,
        performed_by_name=(performed_by_name or (user.full_name if user else None)),
        occurred_at=utcnow(),
    )
    db.add(movement)
    return movement


def apply_stock_change(
    db: Session,
    *,
    item_type: str,
    item_id: int,
    branch_id: int,
    user: Optional[User],
    current_stock: Optional[int] = None,
    delta: Optional[int] = None,
    reason: Optional[str] = None,
    movement_type: str = "adjustment",
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None,
    performed_by_name: Optional[str] = None,
) -> Tuple[StockMovement, int, int]:
    """Apply a stock change to today's locked snapshot and log the movement.

    Exactly one of ``current_stock`` (absolute set) or ``delta`` is used.
    Returns (movement, before, after).
    """
    if current_stock is None and delta is None:
        raise InvalidStockChangeError("Provide current_stock or delta.")

    lock_item(db, item_type, item_id)
    snapshot = ensure_today_snapshot(db, item_type, item_id, branch_id)

    before = int(snapshot.current_stock or 0)
    after = int(current_stock) if current_stock is not None else before + int(delta or 0)
    if after < 0:
        raise InvalidStockChangeError("Stock cannot be negative.")

    snapshot.current_stock = after
    movement = record_movement(
        db,
        branch_id=branch_id,
        item_type=item_type,
        item_id=item_id,
        movement_type=movement_type,
        quantity_before=before,
        quantity_after=after,
        user=user,
        reason=reason,
        reference_type=reference_type,
        reference_id=reference_id,
        performed_by_name=performed_by_name,
    )
    return movement, before, after


def transfer_stock(
    db: Session,
    *,
    item_type: str,
    item_id: int,
    from_branch_id: int,
    to_branch_id: int,
    quantity: int,
    user: Optional[User],
    reason: Optional[str] = None,
    performed_by_name: Optional[str] = None,
) -> Tuple[StockMovement, StockMovement]:
    """Move stock between branches in one transaction (no in-transit state)."""
    if from_branch_id == to_branch_id:
        raise InvalidStockChangeError("Source and destination branches must differ.")
    if quantity < 1:
        raise InvalidStockChangeError("Transfer quantity must be at least 1.")

    # Lock the catalogue item first, then both snapshots in a deterministic order
    # so two opposite transfers cannot deadlock.
    lock_item(db, item_type, item_id)
    snapshots = {}
    for branch_id in sorted({from_branch_id, to_branch_id}):
        snapshots[branch_id] = ensure_today_snapshot(db, item_type, item_id, branch_id)

    source = snapshots[from_branch_id]
    target = snapshots[to_branch_id]
    available = int(source.current_stock or 0)
    if available < quantity:
        raise InsufficientStockError(
            f"Only {available} units available in the source branch."
        )

    source.current_stock = available - quantity
    target_before = int(target.current_stock or 0)
    target.current_stock = target_before + quantity

    # Both rows share one immutable pair token. Ledger rows are never updated
    # after insert (the database enforces that), so the link is written up front.
    pair_token = f"transfer:{uuid.uuid4().hex}"
    out_movement = record_movement(
        db,
        branch_id=from_branch_id,
        item_type=item_type,
        item_id=item_id,
        movement_type="transfer_out",
        quantity_before=available,
        quantity_after=available - quantity,
        user=user,
        reason=reason,
        reference_type="branch_transfer",
        reference_id=pair_token,
        related_branch_id=to_branch_id,
        performed_by_name=performed_by_name,
    )
    in_movement = record_movement(
        db,
        branch_id=to_branch_id,
        item_type=item_type,
        item_id=item_id,
        movement_type="transfer_in",
        quantity_before=target_before,
        quantity_after=target_before + quantity,
        user=user,
        reason=reason,
        reference_type="branch_transfer",
        reference_id=pair_token,
        related_branch_id=from_branch_id,
        performed_by_name=performed_by_name,
    )
    db.flush()
    return out_movement, in_movement
