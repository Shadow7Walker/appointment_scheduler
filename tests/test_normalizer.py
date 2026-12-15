import pytest

from app.exceptions import InvalidInputError
from app.models import (
    Entities,
    EntityExtractionResponse,
    NormalizationResponse,
    Normalized,
    OCRExtractionResponse,
)
from app.normalizer import (
    evaluate_guardrails,
    normalize_department,
    resolve_timezone,
    validate_iso_date,
    validate_iso_time,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-05-15", "2026-05-15"),
        (" 2026-12-31 ", "2026-12-31"),
        ("2026-02-30", None),
        ("15-05-2026", None),
        ("next Friday", None),
        ("", None),
        (None, None),
    ],
)
def test_validate_iso_date(raw: str | None, expected: str | None) -> None:
    assert validate_iso_date(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("15:00", "15:00"),
        ("9:30", "09:30"),
        ("00:00", "00:00"),
        ("23:59", "23:59"),
        ("24:00", None),
        ("12:60", None),
        ("3pm", None),
        ("", None),
        (None, None),
    ],
)
def test_validate_iso_time(raw: str | None, expected: str | None) -> None:
    assert validate_iso_time(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("dentist", "Dentistry"),
        ("Dental.", "Dentistry"),
        ("eye doctor", "Ophthalmology"),
        ("cardiologist", "Cardiology"),
        ("ent", "ENT"),
        ("ICU", "ICU"),
        ("sleep   clinic", "Sleep Clinic"),
        ("   ", None),
        (None, None),
    ],
)
def test_normalize_department(raw: str | None, expected: str | None) -> None:
    assert normalize_department(raw) == expected


def test_resolve_timezone_valid_and_invalid() -> None:
    name, tz = resolve_timezone("America/New_York", "Asia/Kolkata")
    assert name == "America/New_York"
    assert tz.key == "America/New_York"

    default_name, default_tz = resolve_timezone(None, "Asia/Kolkata")
    assert default_name == "Asia/Kolkata"
    assert default_tz.key == "Asia/Kolkata"

    with pytest.raises(InvalidInputError):
        resolve_timezone("Invalid/Zone", "Asia/Kolkata")


def test_evaluate_guardrails_ok() -> None:
    ocr = OCRExtractionResponse(raw_text="Book dentist next Friday at 3pm", confidence=1.0)
    entities = EntityExtractionResponse(
        entities=Entities(date_phrase="next Friday", time_phrase="3pm", department="dentist"),
        entities_confidence=0.95,
    )
    norm = NormalizationResponse(
        normalized=Normalized(date="2026-05-15", time="15:00", tz="Asia/Kolkata"),
        normalization_confidence=0.92,
    )

    result = evaluate_guardrails(ocr, entities, norm, min_confidence=0.5)
    assert result.status == "ok"
    assert result.message is None
    assert result.missing_fields is None
    assert result.appointment is not None
    assert result.appointment.department == "Dentistry"
    assert result.appointment.date == "2026-05-15"
    assert result.appointment.time == "15:00"
    assert result.appointment.tz == "Asia/Kolkata"


def test_evaluate_guardrails_missing_fields() -> None:
    ocr = OCRExtractionResponse(raw_text="Book next Friday", confidence=1.0)
    entities = EntityExtractionResponse(
        entities=Entities(date_phrase="next Friday", time_phrase=None, department=None),
        entities_confidence=0.9,
    )
    norm = NormalizationResponse(
        normalized=Normalized(date="2026-05-15", time=None, tz="Asia/Kolkata"),
        normalization_confidence=0.9,
    )

    result = evaluate_guardrails(ocr, entities, norm, min_confidence=0.5)
    assert result.status == "needs_clarification"
    assert result.appointment is None
    assert result.missing_fields == ["department", "time"]
    assert result.message is not None
    assert "department and time" in result.message


def test_evaluate_guardrails_low_confidence() -> None:
    ocr = OCRExtractionResponse(raw_text="blurry note", confidence=0.25)
    entities = EntityExtractionResponse(
        entities=Entities(date_phrase="Friday", time_phrase="3pm", department="dentist"),
        entities_confidence=0.85,
    )
    norm = NormalizationResponse(
        normalized=Normalized(date="2026-05-15", time="15:00", tz="Asia/Kolkata"),
        normalization_confidence=0.85,
    )

    result = evaluate_guardrails(ocr, entities, norm, min_confidence=0.5)
    assert result.status == "needs_clarification"
    assert result.appointment is None
    assert result.message is not None
    assert "text extraction" in result.message
