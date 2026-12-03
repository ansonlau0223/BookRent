from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.ai_search import AISearchRequest
from app.api.dependencies import bearer_scheme, get_current_user
from app.services.ai_service import handle_ai_message
from app.ai.scope import is_admin_request, is_user_page, safe_assistant_result, scope_response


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
        request.pageContext.visibleTargets = [
            target for target in request.pageContext.visibleTargets
            if not target.strip().lower().startswith("admin")
        ]
        if request.pageContext.currentPage and not is_user_page(request.pageContext.currentPage):
            request.pageContext.currentPage = None

    if is_admin_request(request.query):
        return {**scope_response().model_dump(), "books": []}

    result = handle_ai_message(
        db=db,
        message=request.query,
        page_context=request.pageContext
    )
    return safe_assistant_result(result)
