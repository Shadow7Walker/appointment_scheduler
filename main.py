import logging
import threading
import time
import uuid
import webbrowser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import WEB_DIR, schedule_router, system_router
from app.config import Settings, get_settings
from app.exceptions import AppointmentSchedulerError
from app.services import AppointmentSchedulerService

logger = logging.getLogger(__name__)


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def create_app(
    settings: Settings | None = None,
    scheduler_service: AppointmentSchedulerService | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    _configure_logging(resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = resolved_settings
        application.state.scheduler_service = (
            scheduler_service or AppointmentSchedulerService(settings=resolved_settings)
        )

        browser_timer: threading.Timer | None = None
        if resolved_settings.auto_open_browser:
            ui_url = "http://127.0.0.1:8000/ui"
            browser_timer = threading.Timer(1.5, lambda: webbrowser.open(ui_url))
            browser_timer.daemon = True
            browser_timer.start()

        logger.info(
            "Appointment Scheduler API v%s started (model=%s, tz=%s)",
            resolved_settings.app_version,
            resolved_settings.gemini_model,
            resolved_settings.default_timezone,
        )
        try:
            yield
        finally:
            if browser_timer is not None:
                browser_timer.cancel()
            # Only close internally managed service instances
            if scheduler_service is None:
                application.state.scheduler_service.close()
            logger.info("Appointment Scheduler API shutdown complete.")

    application = FastAPI(
        title="AI-Powered Appointment Scheduler Assistant",
        description=(
            "Backend service that parses natural language or document-based appointment "
            "requests and converts them into structured scheduling data using Google Gemini."
        ),
        version=resolved_settings.app_version,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.1f}"
        logger.info(
            "[%s] %s %s -> %d (%.1f ms)",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    @application.exception_handler(AppointmentSchedulerError)
    async def domain_exception_handler(
        _request: Request,
        exc: AppointmentSchedulerError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    application.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    application.include_router(system_router)
    application.include_router(schedule_router)
    return application


app = create_app()
