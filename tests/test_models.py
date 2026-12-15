import pytest
from pydantic import ValidationError

from app.config import Settings
from app.models import FinalResponse, OCRExtractionResponse, TextRequest


def test_text_request_strips_whitespace() -> None:
    req = TextRequest(text="  Book dentist tomorrow at 3pm  ", timezone="  UTC  ")
    assert req.text == "Book dentist tomorrow at 3pm"
    assert req.timezone == "UTC"


def test_text_request_rejects_blank_text() -> None:
    with pytest.raises(ValidationError):
        TextRequest(text="   ")


def test_text_request_normalizes_blank_timezone_to_none() -> None:
    req = TextRequest(text="Book dentist tomorrow at 3pm", timezone="   ")
    assert req.timezone is None


def test_confidence_bounds_are_enforced() -> None:
    with pytest.raises(ValidationError):
        OCRExtractionResponse(raw_text="hello", confidence=1.5)
    with pytest.raises(ValidationError):
        OCRExtractionResponse(raw_text="hello", confidence=-0.1)


def test_final_response_rejects_invalid_status() -> None:
    with pytest.raises(ValidationError):
        FinalResponse(status="unknown")  # type: ignore[arg-type]


def test_settings_validates_default_timezone() -> None:
    with pytest.raises(ValidationError):
        Settings(DEFAULT_TIMEZONE="Mars/Olympus_Mons", _env_file=None)


def test_settings_parses_cors_origins_and_blank_key() -> None:
    settings = Settings(
        GEMINI_API_KEY="   ",
        CORS_ORIGINS="https://a.example.com, https://b.example.com",
        _env_file=None,
    )
    assert settings.gemini_api_key is None
    assert settings.cors_origin_list == ["https://a.example.com", "https://b.example.com"]
