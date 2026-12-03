import asyncio

from app.db.session import SessionLocal
from app.services.email_service import process_pending_emails


async def email_worker():
    while True:
        db = SessionLocal()

        try:
            await asyncio.to_thread(
                process_pending_emails,
                db
            )

        finally:
            db.close()

        await asyncio.sleep(10)