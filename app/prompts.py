from datetime import datetime

from app.models import Entities


def build_ocr_prompt() -> str:
    """Build the OCR transcription prompt for appointment note/document images."""
    return (
        "Transcribe all visible text from this appointment request image accurately.\n"
        "Rules:\n"
        "- Return the extracted text as faithfully as possible without inventing missing details.\n"
        "- If no readable text is present, return an empty string with a low confidence score.\n"
        "- Provide a realistic confidence score between 0.0 and 1.0 reflecting legibility."
    )


def build_entity_extraction_prompt(raw_text: str) -> str:
    """Build the entity extraction prompt for date, time, and department phrases."""
    return (
        "Extract scheduling entities from the following appointment request text.\n"
        f"Text: {raw_text!r}\n\n"
        "Rules:\n"
        "- date_phrase: exact date or relative day expression "
        "(e.g. 'next Friday', 'May 15', 'tomorrow'), or null if absent.\n"
        "- time_phrase: exact time expression "
        "(e.g. '3pm', '14:30', 'morning'), or null if absent.\n"
        "- department: medical department, specialty, or doctor type requested "
        "(e.g. 'dentist', 'Cardiology'), or null if absent.\n"
        "- Do not guess or fabricate missing fields; leave them null.\n"
        "- Provide a realistic entities_confidence score between 0.0 and 1.0."
    )


def build_normalization_prompt(
    entities: Entities,
    reference_dt: datetime,
    timezone_name: str,
) -> str:
    """Build the date/time normalization prompt anchored to a timezone-aware timestamp."""
    current_date = reference_dt.strftime("%Y-%m-%d")
    current_weekday = reference_dt.strftime("%A")
    current_time = reference_dt.strftime("%H:%M")

    return (
        "Normalize the extracted appointment date and time phrases into ISO formats.\n\n"
        f"Reference timestamp: {current_weekday}, {current_date} {current_time} "
        f"({timezone_name})\n"
        f"Extracted entities JSON: {entities.model_dump_json()}\n\n"
        "Rules:\n"
        "- date: ISO 8601 date in YYYY-MM-DD format, "
        "or null if missing or too vague to resolve.\n"
        "- time: 24-hour time in HH:MM format, "
        "or null if missing or too vague (e.g. 'sometime later') to resolve.\n"
        f"- tz: always set to '{timezone_name}'.\n"
        "- Resolve relative phrases ('today', 'tomorrow', 'next Friday', 'this Monday') "
        "strictly relative to the Reference timestamp above.\n"
        "- Provide a realistic normalization_confidence score between 0.0 and 1.0."
    )
