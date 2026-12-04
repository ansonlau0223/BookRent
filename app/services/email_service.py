import logging
from datetime import datetime, timedelta, timezone

import httpx

from sqlalchemy import or_

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.verification import render_verification_body
from app.models.email_outbox import EmailOutbox


MAX_RETRIES = 3
BASE_RETRY_SECONDS = 30

logger = logging.getLogger(__name__)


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
                            email_job.recipient
                    }
                ],
                "subject":
                    email_job.subject,
                "textContent":
                    render_verification_body(email_job.body)
            },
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
