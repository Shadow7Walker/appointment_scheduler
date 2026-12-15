from typing import Literal

from pydantic import BaseModel, Field, field_validator


class OCRExtractionResponse(BaseModel):
    raw_text: str = Field(
        description="The extracted raw text from the image or text input."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score of the extraction (0.0 to 1.0).",
    )


class Entities(BaseModel):
    date_phrase: str | None = Field(
        default=None,
        description="The extracted date phrase.",
    )
    time_phrase: str | None = Field(
        default=None,
        description="The extracted time phrase.",
    )
    department: str | None = Field(
        default=None,
        description="The requested department or service.",
    )


class EntityExtractionResponse(BaseModel):
    entities: Entities
    entities_confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score of entity extraction (0.0 to 1.0).",
    )


class Normalized(BaseModel):
    date: str | None = Field(default=None, description="ISO date format YYYY-MM-DD")
    time: str | None = Field(default=None, description="24-hour time in HH:MM format")
    tz: str = Field(default="Asia/Kolkata", description="IANA timezone identifier")


class NormalizationResponse(BaseModel):
    normalized: Normalized
    normalization_confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score of normalization (0.0 to 1.0).",
    )


class Appointment(BaseModel):
    department: str = Field(description="Canonical department name.")
    date: str = Field(description="Normalized ISO date (YYYY-MM-DD).")
    time: str = Field(description="Normalized 24-hour time (HH:MM).")
    tz: str = Field(description="IANA timezone identifier.")


class FinalResponse(BaseModel):
    appointment: Appointment | None = Field(
        default=None,
        description="Structured appointment when all required fields are resolved.",
    )
    status: Literal["ok", "needs_clarification"] = Field(
        description="Status: 'ok' or 'needs_clarification'."
    )
    message: str | None = Field(
        default=None,
        description="Clarification message shown when status is 'needs_clarification'.",
    )
    missing_fields: list[str] | None = Field(
        default=None,
        description="List of missing or ambiguous fields when clarification is needed.",
    )


class SchedulePipelineResponse(BaseModel):
    step1_ocr: OCRExtractionResponse
    step2_entities: EntityExtractionResponse
    step3_normalization: NormalizationResponse
    final_output: FinalResponse


class TextRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Natural language appointment request.",
        examples=["Book dentist next Friday at 3pm"],
    )
    timezone: str | None = Field(
        default=None,
        description="Optional IANA timezone override (e.g. 'Asia/Kolkata', 'America/New_York').",
        examples=["Asia/Kolkata"],
    )

    @field_validator("text")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Text cannot be empty or whitespace only.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def normalize_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class HealthResponse(BaseModel):
    status: Literal["healthy", "degraded"]
    version: str
    model: str
    api_key_configured: bool
    default_timezone: str
