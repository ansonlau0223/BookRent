import asyncio
import logging

from app.db.session import SessionLocal
from app.services.email_service import process_pending_emails


logger = logging.getLogger(__name__)


async def email_worker():
    while True:
        db = SessionLocal()

        try:
            work = asyncio.create_task(
                asyncio.to_thread(process_pending_emails, db)
            )
            try:
                await asyncio.shield(work)
            except asyncio.CancelledError:
                await work
                raise
            except Exception:
                logger.exception("Email worker could not process pending jobs")

        finally:
            db.close()

        await asyncio.sleep(10)