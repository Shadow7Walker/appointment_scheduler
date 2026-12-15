from fastapi import Request

from app.config import Settings, get_settings
from app.services import AppointmentSchedulerService


def get_app_settings(request: Request) -> Settings:
    """Return Settings attached to `app.state` (or default cached settings)."""
    settings: Settings | None = getattr(request.app.state, "settings", None)
    return settings if settings is not None else get_settings()


def get_scheduler_service(request: Request) -> AppointmentSchedulerService:
    """Return the shared AppointmentSchedulerService instance attached to `app.state`."""
    service: AppointmentSchedulerService | None = getattr(
        request.app.state, "scheduler_service", None
    )
    if service is None:
        settings = get_app_settings(request)
        service = AppointmentSchedulerService(settings=settings)
        request.app.state.scheduler_service = service
    return service
