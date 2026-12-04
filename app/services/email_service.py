import logging
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import HTTPException

from sqlalchemy import or_

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.verification import render_verification_body, render_verification_html
from app.models.email_outbox import EmailOutbox


MAX_RETRIES = 3
BASE_RETRY_SECONDS = 30

logger = logging.getLogger(__name__)


def provider_idempotency_key(job: EmailOutbox) -> str:
    if job.id is None or job.created_at is None:
        raise ValueError("Email job must be persisted before sending")
    created = job.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    identity = f"bookrent-email:{job.id}:{created.astimezone(timezone.utc).isoformat()}:{job.recipient}"
    return str(uuid5(NAMESPACE_URL, identity))


def send_email_job(
    db: Session,
    email_job: EmailOutbox
):
    try:
        if (
            settings.brevo_api_key is None
            or settings.brevo_sender_email is None
        ):
            raise RuntimeError(
                "Brevo email settings are missing"
            )

        payload = {
            "sender": {"email": settings.brevo_sender_email, "name": settings.brevo_sender_name},
            "to": [{"email": email_job.recipient}],
            "subject": email_job.subject,
            "textContent": render_verification_body(email_job.body),
            "headers": {"idempotencyKey": provider_idempotency_key(email_job)},
        }
        html = render_verification_html(email_job.body)
        if html is not None:
            payload["htmlContent"] = html

        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key":
                    settings.brevo_api_key,
                "Content-Type":
                    "application/json"
            },
            json=payload,
            timeout=10.0
        )

        response.raise_for_status()

        email_job.status = "sent"
        email_job.next_attempt_at = None

        db.commit()

    except Exception:
        email_job.retry_count += 1

        if email_job.retry_count >= MAX_RETRIES:
            email_job.status = "failed"
            email_job.next_attempt_at = None
        else:
            email_job.status = "pending"
            delay = BASE_RETRY_SECONDS * (2 ** (email_job.retry_count - 1))
            email_job.next_attempt_at = datetime.now(timezone.utc) + timedelta(seconds=delay)

        db.commit()

        if email_job.status == "failed":
            logger.error("Email job %s permanently failed after %s attempts", email_job.id, email_job.retry_count, exc_info=True)

        raise


def _failed_email_job(db: Session, job_id: int) -> EmailOutbox:
    job = db.query(EmailOutbox).filter(EmailOutbox.id == job_id).with_for_update().first()
    if job is None:
        raise HTTPException(status_code=404, detail="Email job not found")
    if job.status != "failed":
        raise HTTPException(status_code=409, detail="Email job is not failed")
    return job


def retry_failed_email_job(db: Session, job_id: int):
    job = _failed_email_job(db, job_id)
    job.status = "pending"
    job.retry_count = 0
    job.next_attempt_at = None
    try:
        # Keep the row lock until send_email_job commits the delivery result.
        send_email_job(db, job)
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=502, detail="Email retry failed") from error
    return {"id": job.id, "status": job.status, "retryCount": job.retry_count}


def mark_email_manually_sent(db: Session, job_id: int):
    job = _failed_email_job(db, job_id)
    job.status = "sent_manually"
    job.next_attempt_at = None
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"id": job.id, "status": job.status, "retryCount": job.retry_count}


def process_pending_emails(
    db: Session
):
    pending_jobs = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.status == "pending",
            or_(
                EmailOutbox.next_attempt_at.is_(None),
                EmailOutbox.next_attempt_at <= datetime.now(timezone.utc)
            )
        )
        .order_by(EmailOutbox.id.asc())
        .all()
    )

    for email_job in pending_jobs:
        try:
            send_email_job(
                db,
                email_job
            )

        except Exception:
            logger.exception("Email job %s delivery failed", email_job.id)

def send_admin_alert(
    subject: str,
    body: str
):
    if (
        settings.brevo_api_key is None
        or settings.brevo_sender_email is None
    ):
        return

    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key":
                    settings.brevo_api_key,
                "Content-Type":
                    "application/json"
            },
            json={
                "sender": {
                    "email":
                        settings.brevo_sender_email,
                    "name":
                        settings.brevo_sender_name
                },
                "to": [
                    {
                        "email":
                            settings.admin_email
                    }
                ],
                "subject": subject,
                "textContent": body
            },
            timeout=10.0
        )

        response.raise_for_status()

    except Exception as error:
        print(
            "Admin alert email failed:",
            error
        )
