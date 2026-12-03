from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.rental import (
    RentalCreate,
    RentalResponse
)
from app.services.rental_service import (
    create_rental,
    get_user_rentals
)

router = APIRouter(
    tags=["rentals"]
)


@router.post(
    "/books/{book_id}/rentals",
    response_model=RentalResponse,
    status_code=201
)
def rent_book(
    book_id: int,
    request: RentalCreate,
    idempotency_key: str | None = Header(
    default=None,
    alias="Idempotency-Key"
    ),
    current_user: User = Depends(
        get_current_user
    ),
    db: Session = Depends(get_db)
):
    if idempotency_key is None:
        raise HTTPException(
            status_code=400,
            detail="Idempotency-Key header is required"
        )
    
    return create_rental(
        db,
        current_user.id,
        book_id,
        request.rentalPeriodDays,
        idempotency_key,
        request.pickupLocation
    )

@router.get(
    "/me/rentals",
    response_model=list[RentalResponse]
)
def my_rentals(
    current_user: User = Depends(
        get_current_user
    ),
    db: Session = Depends(get_db)
):
    return get_user_rentals(
        db,
        current_user.id
    )