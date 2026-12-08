from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.food_court import FoodCourt
from app.schemas.food_court import FoodCourtResponse
from app.services.rate_limit import client_key, read_limiter

router = APIRouter(
    prefix="/api/food-courts",
    tags=["Food courts"],
)


@router.get("", response_model=list[FoodCourtResponse])
def get_food_courts(
    request: Request,
    db: Session = Depends(get_db),
):
    """The food courts Night Cravings lists. Public, like the pickup areas."""
    read_limiter.enforce(
        client_key(request, "read-food-courts"),
        "Too many requests. Please slow down.",
    )
    return db.scalars(
        select(FoodCourt).where(FoodCourt.is_active.is_(True)).order_by(FoodCourt.name)
    ).all()
