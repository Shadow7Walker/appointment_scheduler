import logging
import time
from datetime import datetime
from typing import TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from PIL import Image
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.exceptions import ConfigurationError, InvalidInputError, LLMServiceError
from app.models import (
    Entities,
    EntityExtractionResponse,
    NormalizationResponse,
    Normalized,
    OCRExtractionResponse,
    SchedulePipelineResponse,
)
from app.normalizer import (
    evaluate_guardrails,
    resolve_timezone,
    validate_iso_date,
    validate_iso_time,
)
from app.prompts import (
    build_entity_extraction_prompt,
    build_normalization_prompt,
    build_ocr_prompt,
)

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


class AppointmentSchedulerService:
    """Async multi-stage appointment scheduling parser backed by Google Gemini."""

    def __init__(
        self,
        settings: Settings,
        client: genai.Client | None = None,
    ) -> None:
        self.settings = settings
        self.model_name = settings.gemini_model
        self._client: genai.Client | None = client

    def _get_client(self) -> genai.Client:
        if self._client is None:
            api_key = self.settings.gemini_api_key
            if not api_key:
                raise ConfigurationError(
                    "GEMINI_API_KEY is not configured. Set it in your environment or .env file."
                )
            self._client = genai.Client(api_key=api_key)
        return self._client

    def close(self) -> None:
        """Close the underlying GenAI client if it was initialized."""
        if self._client is not None:
            close_fn = getattr(self._client, "close", None)
            if callable(close_fn):
                close_fn()
            self._client = None

    async def _generate_structured(
        self,
        contents: str | list[object],
        schema: type[TModel],
        stage_name: str,
    ) -> TModel:
        client = self._get_client()
        started = time.perf_counter()
        try:
            response = await client.aio.models.generate_content(
                model=self.model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.0,
                ),
            )
        except genai_errors.APIError as exc:
            logger.exception("Gemini API error during %s", stage_name)
            raise LLMServiceError(
                f"Upstream AI service error during {stage_name}."
            ) from exc
        except Exception as exc:
            logger.exception("Unexpected error calling Gemini during %s", stage_name)
            raise LLMServiceError(
                f"Failed to communicate with AI service during {stage_name}."
            ) from exc

        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.debug("Stage '%s' completed in %.1f ms", stage_name, elapsed_ms)

        raw_json = getattr(response, "text", None)
        if not raw_json or not raw_json.strip():
            logger.error("Empty response payload from Gemini during %s", stage_name)
            raise LLMServiceError(f"AI service returned an empty response during {stage_name}.")

        try:
            return schema.model_validate_json(raw_json)
        except ValidationError as exc:
            logger.error(
                "Structured output validation failed during %s: %s",
                stage_name,
                exc,
            )
            raise LLMServiceError(
                f"AI service returned malformed structured data during {stage_name}."
            ) from exc

    async def step1_extract_text(
        self,
        input_data: str | Image.Image,
    ) -> OCRExtractionResponse:
        """Extract raw text directly from strings or via Gemini Vision OCR for images."""
        if isinstance(input_data, str):
            cleaned = input_data.strip()
            if not cleaned:
                raise InvalidInputError("Input text cannot be empty.")
            return OCRExtractionResponse(raw_text=cleaned, confidence=1.0)

        prompt = build_ocr_prompt()
        return await self._generate_structured(
            contents=[prompt, input_data],
            schema=OCRExtractionResponse,
            stage_name="ocr_extraction",
        )

    async def step2_extract_entities(self, raw_text: str) -> EntityExtractionResponse:
        """Extract date phrase, time phrase, and department from raw text."""
        if not raw_text.strip():
            return EntityExtractionResponse(
                entities=Entities(),
                entities_confidence=0.0,
            )

        prompt = build_entity_extraction_prompt(raw_text)
        return await self._generate_structured(
            contents=prompt,
            schema=EntityExtractionResponse,
            stage_name="entity_extraction",
        )

    async def step3_normalize_entities(
        self,
        entity_result: EntityExtractionResponse,
        timezone_name: str,
        reference_dt: datetime,
    ) -> NormalizationResponse:
        """Normalize date and time phrases into ISO YYYY-MM-DD and 24-hour HH:MM formats."""
        entities = entity_result.entities
        if not entities.date_phrase and not entities.time_phrase:
            return NormalizationResponse(
                normalized=Normalized(date=None, time=None, tz=timezone_name),
                normalization_confidence=1.0,
            )

        prompt = build_normalization_prompt(
            entities=entities,
            reference_dt=reference_dt,
            timezone_name=timezone_name,
        )
        result = await self._generate_structured(
            contents=prompt,
            schema=NormalizationResponse,
            stage_name="entity_normalization",
        )

        # Sanitize date/time values so invalid LLM outputs degrade cleanly to guardrails
        sanitized_date = validate_iso_date(result.normalized.date)
        sanitized_time = validate_iso_time(result.normalized.time)

        return NormalizationResponse(
            normalized=Normalized(
                date=sanitized_date,
                time=sanitized_time,
                tz=timezone_name,
            ),
            normalization_confidence=result.normalization_confidence,
        )

    async def process_request(
        self,
        input_data: str | Image.Image,
        timezone: str | None = None,
        reference_datetime: datetime | None = None,
    ) -> SchedulePipelineResponse:
        """Execute the full OCR -> Entity Extraction -> Normalization -> Guardrail pipeline."""
        timezone_name, tz_info = resolve_timezone(timezone, self.settings.default_timezone)
        if reference_datetime is None:
            ref_dt = datetime.now(tz_info)
        elif reference_datetime.tzinfo is None:
            ref_dt = reference_datetime.replace(tzinfo=tz_info)
        else:
            ref_dt = reference_datetime.astimezone(tz_info)

        ocr_result = await self.step1_extract_text(input_data)
        entity_result = await self.step2_extract_entities(ocr_result.raw_text)
        norm_result = await self.step3_normalize_entities(
            entity_result=entity_result,
            timezone_name=timezone_name,
            reference_dt=ref_dt,
        )
        final_output = evaluate_guardrails(
            ocr_result=ocr_result,
            entity_result=entity_result,
            norm_result=norm_result,
            min_confidence=self.settings.min_confidence_threshold,
        )

        return SchedulePipelineResponse(
            step1_ocr=ocr_result,
            step2_entities=entity_result,
            step3_normalization=norm_result,
            final_output=final_output,
        )
