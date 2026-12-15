class AppointmentSchedulerError(Exception):
    """Base domain exception mapped to an HTTP error response."""

    status_code: int = 500

    def __init__(self, detail: str, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class ConfigurationError(AppointmentSchedulerError):
    """Raised when required server configuration (e.g. API key) is missing."""

    status_code = 503


class InvalidInputError(AppointmentSchedulerError):
    """Raised when the client submits invalid text, timezone, or image input."""

    status_code = 400


class ImageTooLargeError(AppointmentSchedulerError):
    """Raised when an uploaded image exceeds the configured size limit."""

    status_code = 413


class LLMServiceError(AppointmentSchedulerError):
    """Raised when the upstream Gemini API fails or returns unusable output."""

    status_code = 502
