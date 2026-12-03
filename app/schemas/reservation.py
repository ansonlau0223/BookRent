from pydantic import BaseModel


class ReservationResponse(BaseModel):
    reservationId: int
    bookId: int
    status: str
    queuePosition: int | None = None
    bookCopyId: str | None = None
