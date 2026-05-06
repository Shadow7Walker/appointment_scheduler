# AI-Powered Appointment Scheduler Assistant

This project is a backend service built with FastAPI and Google GenAI (Gemini 2.5 Pro) to parse natural language or document-based appointment requests and convert them into structured scheduling data. It satisfies the requirements for "Problem Statement 1".

## Architecture

The service uses a sequential pipeline with FastAPI as the backend framework and Google's Gemini LLM with Structured Outputs to parse the request into JSON schemas.

1.  **OCR/Text Extraction (`step1_extract_text`)**: Ingests raw text or image files. If it's an image, Gemini Vision handles the OCR. It returns the raw text and a confidence score.
2.  **Entity Extraction (`step2_extract_entities`)**: Parses the raw text to isolate the date phrase, time phrase, and department.
3.  **Normalization (`step3_normalize_entities`)**: Converts the extracted phrases into an ISO format date (`YYYY-MM-DD`) and time (`HH:MM`) assuming `Asia/Kolkata` as the timezone.
4.  **Final Processing & Guardrails**: Evaluates the normalized values. If any essential component (date, time, department) is missing or ambiguous, it triggers a guardrail response (`"needs_clarification"`). Otherwise, it outputs the complete structured appointment JSON.

## Setup Instructions

1.  **Prerequisites**: [uv](https://github.com/astral-sh/uv) must be installed.
2.  **Environment Variables**: Create a `.env` file in the same directory and add your Google Gemini API key and set the required model:
    ```env
    GEMINI_API_KEY=your_gemini_api_key_here
    GEMINI_MODEL=gemini-2.5-flash
    ```
3.  **Run the Server**:
    ```bash
    uv run uvicorn main:app --reload
    ```
    The server will start at `http://127.0.0.1:8000`. You can access the Swagger UI documentation at `http://127.0.0.1:8000/docs`.

## API Usage Examples

### 1. Text-based Request

**Endpoint**: `POST /api/v1/schedule/text`

**Sample cURL**:
```bash
curl -X 'POST' \
  'http://127.0.0.1:8000/api/v1/schedule/text' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "text": "Book dentist next Friday at 3pm"
}'
```

**Expected JSON Response**:
```json
{
  "step1_ocr": {
    "raw_text": "Book dentist next Friday at 3pm",
    "confidence": 0.99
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
    "message": null
  }
}
```

### 2. Image-based Request

**Endpoint**: `POST /api/v1/schedule/image`

**Sample cURL**:
```bash
curl -X 'POST' \
  'http://127.0.0.1:8000/api/v1/schedule/image' \
  -H 'accept: application/json' \
  -H 'Content-Type: multipart/form-data' \
  -F 'file=@sample_note.png;type=image/png'
```

### 3. Guardrail Example (Ambiguous Request)

**Endpoint**: `POST /api/v1/schedule/text`

**Sample cURL**:
```bash
curl -X 'POST' \
  'http://127.0.0.1:8000/api/v1/schedule/text' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "text": "Book an appointment next Friday"
}'
```

**Expected JSON Response** (Notice the `needs_clarification` status):
```json
{
  "step1_ocr": { ... },
  "step2_entities": { ... },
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
    "message": "Ambiguous date/time or department"
  }
}
```
