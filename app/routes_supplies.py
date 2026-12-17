from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import get_db
from app.deps import current_user
from app.errors import AppError
from app.models import Supply, StockMovement, User
from app.schemas import SupplyIn, MovementIn

router = APIRouter(prefix="/supplies", tags=["supplies"])

def supply_out(s: Supply, stock: int) -> dict:
    return {"id": s.id, "name": s.name, "unit": s.unit, "stock": int(stock)}

def movement_out(m: StockMovement, stock: int) -> dict:
    return {
        "id": m.id,
        "supply_id": m.supply_id,
        "delta": m.delta,
        "reason": m.reason,
        "stock": int(stock),
    }

def current_stock(db: Session, supply_id: int) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(StockMovement.delta), 0))
        .where(StockMovement.supply_id == supply_id)
    )
    return int(total)

@router.post("", status_code=201)
def create_supply(
    body: SupplyIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    exists = AppError(409, "supply_exists", "you already have a supply with that name", "name")

    if db.scalar(select(Supply).where(Supply.user_id == user.id, Supply.name == body.name)):
        raise exists

    supply = Supply(user_id=user.id, name=body.name, unit=body.unit)
    db.add(supply)
    try:
        db.commit()
    except IntegrityError:
        # two requests with the same name at once and the other one won
        db.rollback()
        raise exists
    return supply_out(supply, 0)

@router.get("")
def list_supplies(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Supply, func.coalesce(func.sum(StockMovement.delta), 0))
        .outerjoin(StockMovement, StockMovement.supply_id == Supply.id)
        .where(Supply.user_id == user.id)
        .group_by(Supply.id)
        .order_by(Supply.name)
    )
    return [supply_out(s, total) for s, total in rows]

@router.get("/{supply_id}")
def get_supply(
    supply_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    supply = db.scalar(
        select(Supply).where(Supply.id == supply_id, Supply.user_id == user.id)
    )
    # somebody else's supply gets the same 404 as one that doesn't exist
    if supply is None:
        raise AppError(404, "supply_not_found", "no supply with that id")
    return supply_out(supply, current_stock(db, supply.id))

@router.post("/{supply_id}/movements")
def add_movement(
    supply_id: int,
    body: MovementIn,
    response: Response,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    # locking the supply row makes two requests for the same supply take turns
    # that's how two people can't both use the last 5 units
    supply = db.scalar(
        select(Supply)
        .where(Supply.id == supply_id, Supply.user_id == user.id)
        .with_for_update()
    )
    if supply is None:
        raise AppError(404, "supply_not_found", "no supply with that id")

    # if we've seen this key before this is a retry and we just replay the answer
    earlier = db.scalar(
        select(StockMovement).where(
            StockMovement.user_id == user.id,
            StockMovement.idempotency_key == idempotency_key,
        )
    )
    if earlier is not None:
        if earlier.supply_id != supply.id or earlier.delta != body.delta:
            raise AppError(
                409,
                "idempotency_key_reused",
                "that key was already used for a different request",
            )
        return movement_out(earlier, current_stock(db, supply.id))

    stock = current_stock(db, supply.id)
    if stock + body.delta < 0:
        raise AppError(
            409,
            "insufficient_stock",
            f"only {stock} {supply.unit} in stock",
            "delta",
        )

    move = StockMovement(
        user_id=user.id,
        supply_id=supply.id,
        delta=body.delta,
        reason=body.reason,
        idempotency_key=idempotency_key,
    )
    db.add(move)
    try:
        db.commit()
    except IntegrityError:
        # the same key landed on a different supply at the same moment
        db.rollback()
        raise AppError(409, "request_in_progress", "that key is already being used, try again in a moment")
    response.status_code = 201
    return movement_out(move, stock + body.delta)
