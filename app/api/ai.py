from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import db
from app.db.session import get_db
from app.schemas.ai_search import AISearchRequest
from app.services.ai_service import handle_ai_message


router = APIRouter(
    prefix="/ai",
    tags=["ai"]
)


@router.post(
    "/assistant"
)
def ai_assistant(
    request: AISearchRequest,
    db: Session = Depends(get_db)
):
    return handle_ai_message(
        db=db,
        message=request.query,
        page_context=request.pageContext
    )