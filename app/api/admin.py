from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.email_outbox import EmailOutbox
from app.api.dependencies import require_admin
from app.models.user import User
from app.services.email_service import send_email_job


router = APIRouter(
    prefix="/admin",
    tags=["admin"]
)


@router.get("/dashboard")
def admin_dashboard(
    current_admin: User = Depends(
        require_admin
    )
):
    return {
        "message": "Admin access granted",
        "adminEmail": current_admin.email
    }

@router.get("/failed-emails")
def get_failed_emails(
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    failed_jobs = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.status == "failed"
        )
        .order_by(
            EmailOutbox.id.desc()
        )
        .all()
    )

    return [
        {
            "id": job.id,
            "recipient": job.recipient,
            "subject": job.subject,
            "status": job.status,
            "retryCount": job.retry_count
        }
        for job in failed_jobs
    ]

@router.post(
    "/failed-emails/{job_id}/retry"
)
def retry_failed_email(
    job_id: int,
    current_admin: User = Depends(
        require_admin
    ),
    db: Session = Depends(get_db)
):
    email_job = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.id == job_id
        )
        .first()
    )

    if email_job is None:
        raise HTTPException(
            status_code=404,
            detail="Email job not found"
        )

    if email_job.status != "failed":
        raise HTTPException(
            status_code=409,
            detail="Email job is not failed"
        )

    email_job.status = "pending"
    email_job.retry_count = 0

    db.commit()
    db.refresh(email_job)

    try:
        send_email_job(
            db,
            email_job
        )

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Email retry failed"
        )

    return {
        "id": email_job.id,
        "status": email_job.status,
        "retryCount": email_job.retry_count
    }