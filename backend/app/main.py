import asyncio
import logging
import time
from contextlib import asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health, samples, sessions
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import setup_logging
from app.core.memory import give_back
from app.services import storage

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger("insightpilot")

CLEANUP_EVERY_SECONDS = 60 * 60


async def delete_old_uploads() -> None:
    """Every hour, delete uploads older than SESSION_TTL_HOURS (24 by default)."""
    while True:
        deleted = await asyncio.to_thread(storage.delete_expired)
        if deleted:
            logger.info("Deleted %s expired upload(s)", deleted)
        await asyncio.sleep(CLEANUP_EVERY_SECONDS)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.worker_threads:
        # Fewer requests worked on at once: on a small server two big files at the same
        # time are what runs out of memory. Others wait their turn instead.
        anyio.to_thread.current_default_thread_limiter().total_tokens = settings.worker_threads
    task = asyncio.create_task(delete_old_uploads())
    yield
    task.cancel()


app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # The browser may read the PDF's file name only if it is listed here.
    expose_headers=["Content-Disposition"],
)

register_exception_handlers(app)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    if settings.trim_memory:
        give_back(request.url.path)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %s (%.0f ms)", request.method, request.url.path, response.status_code, duration_ms
    )
    return response


app.include_router(health.router, prefix="/api")
app.include_router(sessions.router, prefix="/api")
app.include_router(samples.router, prefix="/api")
