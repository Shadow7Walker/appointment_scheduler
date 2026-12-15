import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from app.config import Settings
from app.exceptions import ConfigurationError, LLMServiceError
from app.services import AppointmentSchedulerService
from tests.conftest import FakeGeminiClient, FakeResponse


async def test_process_text_request_skips_ocr_llm_call(test_settings: Settings) -> None:
    client = FakeGeminiClient(
        [
            FakeResponse(
                json.dumps(
                    {
                        "entities": {
                            "date_phrase": "next Friday",
                            "time_phrase": "3pm",
                            "department": "dentist",
                        },
                        "entities_confidence": 0.95,
                    }
                )
            ),
            FakeResponse(
                json.dumps(
                    {
                        "normalized": {
                            "date": "2026-12-18",
                            "time": "15:00",
                            "tz": "Asia/Kolkata",
                        },
                        "normalization_confidence": 0.94,
                    }
                )
            ),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=client)

    ref_dt = datetime(2026, 12, 16, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = await service.process_request(
        "  Book dentist next Friday at 3pm  ",
        reference_datetime=ref_dt,
    )

    # Plain text skips OCR LLM call -> only entity extraction + normalization run
    assert len(client.aio.models.calls) == 2
    assert result.step1_ocr.raw_text == "Book dentist next Friday at 3pm"
    assert result.step1_ocr.confidence == 1.0
    assert result.final_output.status == "ok"
    assert result.final_output.appointment is not None
    assert result.final_output.appointment.department == "Dentistry"
    assert result.final_output.appointment.date == "2026-12-18"
    assert result.final_output.appointment.time == "15:00"
    assert result.final_output.appointment.tz == "Asia/Kolkata"

    # Reference weekday/date/time should be embedded into normalization prompt
    norm_prompt = client.aio.models.calls[1]["contents"]
    assert "Wednesday, 2026-12-16 10:00 (Asia/Kolkata)" in norm_prompt

    service.close()
    assert client.closed is True


async def test_process_image_request_runs_all_three_stages(test_settings: Settings) -> None:
    client = FakeGeminiClient(
        [
            FakeResponse(
                json.dumps(
                    {
                        "raw_text": "Cardiologist tomorrow 10:30 AM",
                        "confidence": 0.91,
                    }
                )
            ),
            FakeResponse(
                json.dumps(
                    {
                        "entities": {
                            "date_phrase": "tomorrow",
                            "time_phrase": "10:30 AM",
                            "department": "Cardiologist",
                        },
                        "entities_confidence": 0.96,
                    }
                )
            ),
            FakeResponse(
                json.dumps(
                    {
                        "normalized": {
                            "date": "2026-12-17",
                            "time": "10:30",
                            "tz": "UTC",
                        },
                        "normalization_confidence": 0.93,
                    }
                )
            ),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=client)
    image = Image.new("RGB", (32, 32), color=(255, 255, 255))

    result = await service.process_request(image, timezone="UTC")

    assert len(client.aio.models.calls) == 3
    assert result.step1_ocr.raw_text == "Cardiologist tomorrow 10:30 AM"
    assert result.final_output.status == "ok"
    assert result.final_output.appointment is not None
    assert result.final_output.appointment.department == "Cardiology"
    assert result.final_output.appointment.tz == "UTC"


async def test_short_circuits_when_ocr_is_empty(test_settings: Settings) -> None:
    client = FakeGeminiClient(
        [
            FakeResponse(json.dumps({"raw_text": "   ", "confidence": 0.1})),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=client)
    image = Image.new("RGB", (16, 16))

    result = await service.process_request(image)

    # Only OCR call ran; steps 2 and 3 short-circuited
    assert len(client.aio.models.calls) == 1
    assert result.final_output.status == "needs_clarification"
    assert result.final_output.missing_fields == ["department", "date", "time"]


async def test_short_circuits_normalization_when_no_date_or_time(
    test_settings: Settings,
) -> None:
    client = FakeGeminiClient(
        [
            FakeResponse(
                json.dumps(
                    {
                        "entities": {
                            "date_phrase": None,
                            "time_phrase": None,
                            "department": "dermatologist",
                        },
                        "entities_confidence": 0.9,
                    }
                )
            ),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=client)

    result = await service.process_request("I need a dermatologist")

    assert len(client.aio.models.calls) == 1
    assert result.final_output.status == "needs_clarification"
    assert result.final_output.missing_fields == ["date", "time"]


async def test_invalid_llm_date_time_degrades_to_guardrail(test_settings: Settings) -> None:
    client = FakeGeminiClient(
        [
            FakeResponse(
                json.dumps(
                    {
                        "entities": {
                            "date_phrase": "soon",
                            "time_phrase": "later",
                            "department": "dentist",
                        },
                        "entities_confidence": 0.9,
                    }
                )
            ),
            FakeResponse(
                json.dumps(
                    {
                        "normalized": {
                            "date": "2026-02-30",
                            "time": "25:99",
                            "tz": "Asia/Kolkata",
                        },
                        "normalization_confidence": 0.85,
                    }
                )
            ),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=client)

    result = await service.process_request("Book dentist soon later")

    assert result.step3_normalization.normalized.date is None
    assert result.step3_normalization.normalized.time is None
    assert result.final_output.status == "needs_clarification"
    assert result.final_output.missing_fields == ["date", "time"]


async def test_missing_api_key_raises_configuration_error() -> None:
    settings = Settings(GEMINI_API_KEY=None, _env_file=None)
    service = AppointmentSchedulerService(settings=settings)

    with pytest.raises(ConfigurationError):
        await service.process_request("Book dentist tomorrow at 3pm")


async def test_empty_llm_response_raises_llm_service_error(test_settings: Settings) -> None:
    client = FakeGeminiClient([FakeResponse(text=None)])
    service = AppointmentSchedulerService(settings=test_settings, client=client)

    with pytest.raises(LLMServiceError):
        await service.process_request("Book dentist tomorrow at 3pm")


async def test_malformed_json_raises_llm_service_error(test_settings: Settings) -> None:
    client = FakeGeminiClient([FakeResponse(text="not-valid-json")])
    service = AppointmentSchedulerService(settings=test_settings, client=client)

    with pytest.raises(LLMServiceError):
        await service.process_request("Book dentist tomorrow at 3pm")
