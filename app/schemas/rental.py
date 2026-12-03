from datetime import date

from pydantic import BaseModel, Field, field_validator


class RentalCreate(BaseModel):
    rentalPeriodDays: int = Field(
        default=30,
        ge=1,
        le=90
    )

    pickupLocation: str | None = Field(default=None, max_length=200)

    @field_validator("pickupLocation", mode="before")
    @classmethod
    def normalize_pickup_location(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value


class RentalResponse(BaseModel):
    rentalId: int
    bookId: int
    bookCopyId: str
    startDate: date
    dueDate: date
    status: str
    pickupLocation: str | None = None
    pickupStatus: str = "awaiting_pickup"