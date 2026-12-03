from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.ai_search import AISearchRequest
from app.api.dependencies import bearer_scheme, get_current_user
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
    db: Session = Depends(get_db),
    credentials = Depends(bearer_scheme)
):
    role = None
    if credentials is not None:
        try:
            role = get_current_user(credentials, db).role
        except HTTPException:
            pass

    if request.pageContext is not None:
        request.pageContext.role = role
        request.pageContext.loggedIn = role is not None

    result = handle_ai_message(
        db=db,
        message=request.query,
        page_context=request.pageContext
    )
    if role != "admin" and (
        result.get("page") == "/admin.html"
        or (result.get("target") or "").startswith("admin-")
    ):
        result["page"] = None
        result["target"] = None
        result["message"] = "Admin functions are available to administrators only."

    return result
