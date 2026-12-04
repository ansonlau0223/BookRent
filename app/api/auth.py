from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.user import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse,
    VerifyEmailRequest,
    ResendVerificationRequest,
    MessageResponse,
)

from app.services.user_service import (
    create_user,
    login_user,
    get_user_profile,
    verify_email,
    resend_verification,
)

from app.api.dependencies import get_current_user
from app.models.user import User

router = APIRouter(
    prefix="/auth",
    tags=["auth"]
)


@router.post("/verify-email", response_model=MessageResponse)
def verify_email_endpoint(request: VerifyEmailRequest, db: Session = Depends(get_db)):
    verify_email(db, request.token)
    return {"message": "Email verified successfully. You can now log in."}


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification_endpoint(request: ResendVerificationRequest, db: Session = Depends(get_db)):
    resend_verification(db, request.email)
    return {"message": "If this account requires verification, a new email has been sent."}


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201
)
def register_user(
    request: UserRegister,
    db: Session = Depends(get_db)
):
    user = create_user(
        db,
        request.email,
        request.password
    )

    if user is None:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    return user

@router.post(
    "/login",
    response_model=TokenResponse
)
def login(
    request: UserLogin,
    db: Session = Depends(get_db)
):
    token = login_user(
        db,
        request.email,
        request.password
    )

    if token is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    return {
        "access_token": token,
        "token_type": "bearer"
    }

@router.get(
    "/me",
    response_model=UserResponse
)
def get_me(
    current_user: User = Depends(
        get_current_user
    )
):
    return current_user

@router.get("/profile")
def get_profile(
    current_user: User = Depends(
        get_current_user
    ),
    db: Session = Depends(get_db)
):
    return get_user_profile(
        db=db,
        user_id=current_user.id
    )
