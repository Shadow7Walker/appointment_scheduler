# AI-Powered Appointment Scheduler Assistant

A modular, async FastAPI backend service powered by Google GenAI (Gemini) Structured Outputs that converts natural language text or scanned/photographed appointment requests into validated, structured scheduling data.

## Architecture

The service processes requests through an async four-stage pipeline:

1. **OCR / Text Extraction (`step1_extract_text`)**:
   - Plain text requests are cleaned and passed through directly with confidence `1.0` (avoiding unnecessary LLM round-trips).
   - Image uploads (JPEG, PNG, WebP, GIF, BMP, TIFF) are validated for MIME type, size limit, and decodability before Gemini Vision OCR extracts the raw text and confidence score.
2. **Entity Extraction (`step2_extract_entities`)**:
   - Extracts `date_phrase`, `time_phrase`, and `department` from the raw text using Gemini Structured Outputs.
   - Short-circuits when OCR returns no readable text.
3. **Timezone-Aware Normalization (`step3_normalize_entities`)**:
   - Normalizes date and time phrases into strict ISO `YYYY-MM-DD` and 24-hour `HH:MM` formats anchored to the current date, weekday, and time in the target IANA timezone (default `Asia/Kolkata`, overridable per request).
   - Post-validates calendar dates and clock times deterministically so invalid LLM outputs degrade safely to clarification rather than failing.
4. **Department Canonicalization & Guardrails (`evaluate_guardrails`)**:
   - Maps common clinical aliases (e.g. `dentist` → `Dentistry`, `eye doctor` → `Ophthalmology`, `cardiologist` → `Cardiology`, `ent` → `ENT`).
   - Checks for missing/invalid fields and low confidence scores across all stages, returning either `"ok"` with the structured `appointment` or `"needs_clarification"` with an actionable message and `missing_fields`.

## Project Structure

```text
appointment_scheduler/
├── app/
│   ├── api/
│   │   ├── dependencies.py   # FastAPI dependency providers
│   │   └── routes.py         # System (/, /ui, /health) and v1 scheduling endpoints
│   ├── web/
│   │   ├── index.html        # Built-in Web GUI markup
│   │   ├── styles.css        # Responsive light/dark UI styles
│   │   └── app.js            # Interactive API client & pipeline inspector
│   ├── config.py             # Typed pydantic-settings configuration
│   ├── exceptions.py         # Domain exceptions mapped to HTTP status codes
│   ├── models.py             # Pydantic v2 request/response schemas
│   ├── normalizer.py         # Date/time validation, department aliases, guardrails
│   ├── prompts.py            # Prompt builders for OCR, extraction, normalization
│   └── services.py           # Async Gemini client & pipeline orchestration
├── tests/                    # Unit & API integration test suite
├── main.py                   # FastAPI app factory, lifespan, middleware, entrypoint
├── .env.example              # Environment configuration template
└── pyproject.toml            # Dependencies & pytest/ruff tool config
```

## Setup Instructions

1. **Prerequisites**: Install [uv](https://github.com/astral-sh/uv) (Python `>=3.12`).
2. **Configure Environment**: Copy `.env.example` to `.env` and set your Gemini API key:
   ```bash
   cp .env.example .env
   ```
   Key environment variables:
   | Variable | Default | Description |
   | --- | --- | --- |
   | `GEMINI_API_KEY` | *(required)* | Google Gemini API key |
   | `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
   | `DEFAULT_TIMEZONE` | `Asia/Kolkata` | Default IANA timezone for normalization |
   | `MIN_CONFIDENCE_THRESHOLD` | `0.5` | Minimum stage confidence (`0.0`–`1.0`) before requesting clarification |
   | `MAX_IMAGE_SIZE_MB` | `10` | Maximum allowed upload size for image requests |
   | `AUTO_OPEN_BROWSER` | `false` | Open Web GUI (`/ui`) automatically on startup when `true` |
   | `CORS_ORIGINS` | `*` | Comma-separated list of allowed CORS origins |
   | `LOG_LEVEL` | `INFO` | Application logging level |

3. **Run the Server**:
   ```bash
   uv run uvicorn main:app --reload
   ```
   - **Web GUI:** `http://127.0.0.1:8000/ui`
   - **Swagger UI:** `http://127.0.0.1:8000/docs`
   - **Health check:** `http://127.0.0.1:8000/health`

## API Endpoints & Examples

### 1. Health Check — `GET /health`

```bash
curl http://127.0.0.1:8000/health
```

### 2. Text-Based Request — `POST /api/v1/schedule/text`

```bash
curl -X POST 'http://127.0.0.1:8000/api/v1/schedule/text' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Book dentist next Friday at 3pm",
    "timezone": "Asia/Kolkata"
  }'
```

(`timezone` is optional and defaults to `DEFAULT_TIMEZONE`.)

**Sample Response (`ok`):**
```json
{
  "step1_ocr": {
    "raw_text": "Book dentist next Friday at 3pm",
    "confidence": 1.0
  },
  "step2_entities": {
    "entities": {
      "date_phrase": "next Friday",
      "time_phrase": "3pm",
      "department": "dentist"
    },
    "entities_confidence": 0.95
  },
  "step3_normalization": {
    "normalized": {
      "date": "2026-05-15",
      "time": "15:00",
      "tz": "Asia/Kolkata"
    },
    "normalization_confidence": 0.95
  },
  "final_output": {
    "appointment": {
      "department": "Dentistry",
      "date": "2026-05-15",
      "time": "15:00",
      "tz": "Asia/Kolkata"
    },
    "status": "ok",
    "message": null,
    "missing_fields": null
  }
}
```

### 3. Image-Based Request — `POST /api/v1/schedule/image`

```bash
curl -X POST 'http://127.0.0.1:8000/api/v1/schedule/image' \
  -H 'accept: application/json' \
  -F 'file=@sample_note.png;type=image/png' \
  -F 'timezone=Asia/Kolkata'
```

### 4. Guardrail Example (Ambiguous Request)

```bash
curl -X POST 'http://127.0.0.1:8000/api/v1/schedule/text' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Book an appointment next Friday"
  }'
```

**Sample Response (`needs_clarification`):**
```json
{
  "step1_ocr": {
    "raw_text": "Book an appointment next Friday",
    "confidence": 1.0
  },
  "step2_entities": {
    "entities": {
      "date_phrase": "next Friday",
      "time_phrase": null,
      "department": null
    },
    "entities_confidence": 0.92
  },
  "step3_normalization": {
    "normalized": {
      "date": "2026-05-15",
      "time": null,
      "tz": "Asia/Kolkata"
    },
    "normalization_confidence": 0.9
  },
  "final_output": {
    "appointment": null,
    "status": "needs_clarification",
    "message": "Ambiguous or missing department and time. Please specify the department and time to schedule the appointment.",
    "missing_fields": ["department", "time"]
  }
}
```

## Development & Testing

```bash
# Run unit and API integration tests
uv run pytest -v

# Run linter checks
uv run ruff check .
```
