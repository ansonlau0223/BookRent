from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import asyncio
from contextlib import asynccontextmanager, suppress
from sqlalchemy import text
import logging
import uuid

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi import Request
from app.db.session import SessionLocal
from app.workers.email_worker import email_worker
from app.services.email_service import send_admin_alert
from app.api import auth, books, rentals, reservations, ai, admin

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s "
        "%(levelname)s "
        "%(message)s"
    )
)

logger = logging.getLogger(
    "bookrent"
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    worker_task = asyncio.create_task(
        email_worker()
    )

    try:
        yield
    finally:
        worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task

app = FastAPI(
    title="BookRent API",
    version="0.1.0",
    lifespan=lifespan
)

@app.middleware("http")
async def request_logging(
    request: Request,
    call_next
):
    correlation_id = (
        request.headers.get(
            "X-Correlation-ID"
        )
        or str(uuid.uuid4())
    )

    request.state.correlation_id = (
        correlation_id
    )

    logger.info(
        "request_started "
        f"correlation_id={correlation_id} "
        f"method={request.method} "
        f"path={request.url.path}"
    )

    response = await call_next(
        request
    )

    response.headers[
        "X-Correlation-ID"
    ] = correlation_id

    logger.info(
        "request_finished "
        f"correlation_id={correlation_id} "
        f"status={response.status_code}"
    )

    return response

@app.exception_handler(Exception)
async def global_exception_handler(
    request: Request,
    exc: Exception
):
    correlation_id = getattr(
        request.state,
        "correlation_id",
        "unknown"
    )

    logger.exception(
        "unhandled_error "
        f"correlation_id={correlation_id}"
    )

    await asyncio.to_thread(
        send_admin_alert,
        "BookRent server error",
        (
            "An unexpected server error occurred.\n\n"
            f"Correlation ID: {correlation_id}\n"
            f"Method: {request.method}\n"
            f"Path: {request.url.path}\n"
            f"Error: {type(exc).__name__}: {exc}"
        )
    )

    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "correlationId": correlation_id
        }
    )

@app.exception_handler(
    RequestValidationError
)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):
    correlation_id = getattr(
        request.state,
        "correlation_id",
        "unknown"
    )

    return JSONResponse(
        status_code=400,
        content={
            "detail": "Invalid request",
            "errors": exc.errors(),
            "correlationId": correlation_id
        }
    )

app.include_router(books.router)
app.include_router(auth.router)
app.include_router(rentals.router)
app.include_router(reservations.router)
app.include_router(ai.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    return {
        "status": "ok"
    }

@app.get("/health/live")
def liveness():
    return {
        "status": "ok"
    }


@app.get(
    "/health/ready",
    responses={503: {"description": "Database unavailable"}}
)
def readiness():
    db = SessionLocal()

    try:
        db.execute(
            text("SELECT 1")
        )

        return {
            "status": "ready"
        }

    except Exception:
        logger.exception("Readiness check failed: database unavailable")
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "detail": "Database unavailable"}
        )
    finally:
        db.close()

app.mount(
    "/",
    StaticFiles(
        directory="frontend",
        html=True
    ),
    name="frontend"
)