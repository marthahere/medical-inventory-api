from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import get_db
from app.deps import current_user
from app.errors import AppError
from app.models import Supply, User
from app.schemas import SupplyIn

router = APIRouter(prefix="/supplies", tags=["supplies"])

def supply_out(s: Supply) -> dict:
    return {"id": s.id, "name": s.name, "unit": s.unit}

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
    return supply_out(supply)

@router.get("")
def list_supplies(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Supply).where(Supply.user_id == user.id).order_by(Supply.name)
    )
    return [supply_out(s) for s in rows]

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
    return supply_out(supply)
