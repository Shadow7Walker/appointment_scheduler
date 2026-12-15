import json

from fastapi.testclient import TestClient

from app.config import Settings
from app.services import AppointmentSchedulerService
from main import create_app
from tests.conftest import FakeGeminiClient, FakeResponse


def test_root_and_health_endpoints(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    with TestClient(app) as client:
        root_res = client.get("/")
        assert root_res.status_code == 200
        assert "X-Request-ID" in root_res.headers
        assert "X-Process-Time-Ms" in root_res.headers

        health_res = client.get("/health")
        assert health_res.status_code == 200
        payload = health_res.json()
        assert payload["status"] == "healthy"
        assert payload["api_key_configured"] is True
        assert payload["model"] == "gemini-2.5-flash"


def test_web_ui_and_static_assets(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)
    with TestClient(app) as client:
        ui_res = client.get("/ui")
        assert ui_res.status_code == 200
        assert "text/html" in ui_res.headers["content-type"]
        assert "Appointment Scheduler" in ui_res.text

        css_res = client.get("/static/styles.css")
        assert css_res.status_code == 200
        assert "text/css" in css_res.headers["content-type"]

        js_res = client.get("/static/app.js")
        assert js_res.status_code == 200
        assert "javascript" in js_res.headers["content-type"]


def test_health_degraded_without_api_key() -> None:
    settings = Settings(GEMINI_API_KEY=None, AUTO_OPEN_BROWSER=False, _env_file=None)
    app = create_app(settings=settings)
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "degraded"
        assert res.json()["api_key_configured"] is False


def test_schedule_text_success(test_settings: Settings) -> None:
    fake_llm = FakeGeminiClient(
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
                        "normalization_confidence": 0.95,
                    }
                )
            ),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=fake_llm)
    app = create_app(settings=test_settings, scheduler_service=service)

    with TestClient(app) as client:
        res = client.post(
            "/api/v1/schedule/text",
            json={"text": "Book dentist next Friday at 3pm"},
        )

    assert res.status_code == 200
    body = res.json()
    assert body["final_output"]["status"] == "ok"
    assert body["final_output"]["appointment"] == {
        "department": "Dentistry",
        "date": "2026-12-18",
        "time": "15:00",
        "tz": "Asia/Kolkata",
    }


def test_schedule_text_validation_and_error_codes(test_settings: Settings) -> None:
    fake_llm = FakeGeminiClient([RuntimeError("network down")])
    service = AppointmentSchedulerService(settings=test_settings, client=fake_llm)
    app = create_app(settings=test_settings, scheduler_service=service)

    with TestClient(app) as client:
        blank_res = client.post("/api/v1/schedule/text", json={"text": "   "})
        assert blank_res.status_code == 422

        bad_tz_res = client.post(
            "/api/v1/schedule/text",
            json={"text": "Book dentist tomorrow at 3pm", "timezone": "Not/A_Zone"},
        )
        assert bad_tz_res.status_code == 400

        upstream_err = client.post(
            "/api/v1/schedule/text",
            json={"text": "Book dentist tomorrow at 3pm"},
        )
        assert upstream_err.status_code == 502


def test_schedule_text_missing_api_key_returns_503() -> None:
    settings = Settings(GEMINI_API_KEY=None, AUTO_OPEN_BROWSER=False, _env_file=None)
    app = create_app(settings=settings)
    with TestClient(app) as client:
        res = client.post(
            "/api/v1/schedule/text",
            json={"text": "Book dentist tomorrow at 3pm"},
        )
    assert res.status_code == 503


def test_schedule_image_success_and_validation(
    test_settings: Settings,
    sample_png_bytes: bytes,
) -> None:
    fake_llm = FakeGeminiClient(
        [
            FakeResponse(
                json.dumps({"raw_text": "Eye doctor Friday 11am", "confidence": 0.92})
            ),
            FakeResponse(
                json.dumps(
                    {
                        "entities": {
                            "date_phrase": "Friday",
                            "time_phrase": "11am",
                            "department": "Eye doctor",
                        },
                        "entities_confidence": 0.94,
                    }
                )
            ),
            FakeResponse(
                json.dumps(
                    {
                        "normalized": {
                            "date": "2026-12-18",
                            "time": "11:00",
                            "tz": "Europe/London",
                        },
                        "normalization_confidence": 0.93,
                    }
                )
            ),
        ]
    )
    service = AppointmentSchedulerService(settings=test_settings, client=fake_llm)
    app = create_app(settings=test_settings, scheduler_service=service)

    with TestClient(app) as client:
        ok_res = client.post(
            "/api/v1/schedule/image",
            files={"file": ("note.png", sample_png_bytes, "image/png")},
            data={"timezone": "Europe/London"},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["final_output"]["appointment"]["department"] == "Ophthalmology"
        assert ok_res.json()["final_output"]["appointment"]["tz"] == "Europe/London"

        wrong_type = client.post(
            "/api/v1/schedule/image",
            files={"file": ("note.txt", b"hello", "text/plain")},
        )
        assert wrong_type.status_code == 400

        empty_file = client.post(
            "/api/v1/schedule/image",
            files={"file": ("empty.png", b"", "image/png")},
        )
        assert empty_file.status_code == 400

        corrupt_image = client.post(
            "/api/v1/schedule/image",
            files={"file": ("fake.png", b"not-a-real-png", "image/png")},
        )
        assert corrupt_image.status_code == 400

        oversized = client.post(
            "/api/v1/schedule/image",
            files={"file": ("big.png", b"x" * (1024 * 1024 + 10), "image/png")},
        )
        assert oversized.status_code == 413
