import io
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from app.api.dependencies import get_app_settings, get_scheduler_service
from app.config import Settings
from app.exceptions import ImageTooLargeError, InvalidInputError
from app.models import HealthResponse, SchedulePipelineResponse, TextRequest
from app.services import AppointmentSchedulerService

ALLOWED_IMAGE_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/jpg",
        "image/png",
        "image/webp",
        "image/gif",
        "image/bmp",
        "image/tiff",
    }
)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

system_router = APIRouter(tags=["System"])
schedule_router = APIRouter(prefix="/api/v1/schedule", tags=["Scheduling"])


@system_router.get("/", summary="Root Endpoint")
async def read_root() -> dict[str, str]:
    return {
        "message": (
            "Welcome to the AI-Powered Appointment Scheduler API. "
            "Visit /ui for the Web GUI, /docs for Swagger UI, or /health for service status."
        )
    }


@system_router.get("/ui", include_in_schema=False)
async def serve_web_ui() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@system_router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health Check",
)
async def health_check(
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    api_key_configured = bool(settings.gemini_api_key)
    return HealthResponse(
        status="healthy" if api_key_configured else "degraded",
        version=settings.app_version,
        model=settings.gemini_model,
        api_key_configured=api_key_configured,
        default_timezone=settings.default_timezone,
    )


@schedule_router.post(
    "/text",
    response_model=SchedulePipelineResponse,
    response_model_exclude_none=False,
    summary="Process a text-based appointment request",
)
async def schedule_text(
    request: TextRequest,
    service: AppointmentSchedulerService = Depends(get_scheduler_service),
) -> SchedulePipelineResponse:
    """
    Process a typed natural language appointment request.

    Example: `"Book dentist next Friday at 3pm"`
    """
    return await service.process_request(
        input_data=request.text,
        timezone=request.timezone,
    )


@schedule_router.post(
    "/image",
    response_model=SchedulePipelineResponse,
    response_model_exclude_none=False,
    summary="Process an image-based appointment request",
)
async def schedule_image(
    file: UploadFile = File(..., description="Image file containing an appointment request."),
    timezone: str | None = Form(
        default=None,
        description="Optional IANA timezone override (e.g. 'Asia/Kolkata').",
    ),
    settings: Settings = Depends(get_app_settings),
    service: AppointmentSchedulerService = Depends(get_scheduler_service),
) -> SchedulePipelineResponse:
    """
    Process a scanned note or photo of an appointment request.

    Supported formats: JPEG, PNG, WebP, GIF, BMP, TIFF.
    """
    content_type = (file.content_type or "").lower().split(";")[0].strip()
    if content_type not in ALLOWED_IMAGE_MIME_TYPES:
        raise InvalidInputError(
            f"Unsupported file type '{file.content_type or 'unknown'}'. "
            "Please upload a valid image (JPEG, PNG, WebP, GIF, BMP, or TIFF)."
        )

    max_bytes = settings.max_image_size_bytes
    contents = await file.read(max_bytes + 1)
    await file.close()

    if not contents:
        raise InvalidInputError("Uploaded image file is empty.")

    if len(contents) > max_bytes:
        raise ImageTooLargeError(
            f"Image exceeds maximum allowed size of {settings.max_image_size_mb} MB."
        )

    try:
        image = Image.open(io.BytesIO(contents))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidInputError("Uploaded file could not be decoded as a valid image.") from exc

    try:
        return await service.process_request(
            input_data=image,
            timezone=timezone.strip() if timezone and timezone.strip() else None,
        )
    finally:
        image.close()
