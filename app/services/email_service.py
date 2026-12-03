import httpx

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.email_outbox import EmailOutbox


MAX_RETRIES = 3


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
                    email_job.body
            },
            timeout=10.0
        )

        response.raise_for_status()

        email_job.status = "sent"

        db.commit()

    except Exception:
        email_job.retry_count += 1

        if email_job.retry_count >= MAX_RETRIES:
            email_job.status = "failed"
        else:
            email_job.status = "pending"

        db.commit()

        raise


def process_pending_emails(
    db: Session
):
    pending_jobs = (
        db.query(EmailOutbox)
        .filter(
            EmailOutbox.status == "pending"
        )
        .all()
    )

    for email_job in pending_jobs:
        try:
            send_email_job(
                db,
                email_job
            )

        except Exception as error:
            print(error)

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