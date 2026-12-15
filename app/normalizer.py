import re
from datetime import date as dt_date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.exceptions import InvalidInputError
from app.models import (
    Appointment,
    EntityExtractionResponse,
    FinalResponse,
    NormalizationResponse,
    OCRExtractionResponse,
)

# Canonical mapping from colloquial or abbreviated department terms to standard names.
DEPARTMENT_ALIASES: dict[str, str] = {
    "dentist": "Dentistry",
    "dental": "Dentistry",
    "dentistry": "Dentistry",
    "orthodontist": "Dentistry",
    "tooth doctor": "Dentistry",
    "cardiologist": "Cardiology",
    "cardiology": "Cardiology",
    "heart doctor": "Cardiology",
    "heart specialist": "Cardiology",
    "dermatologist": "Dermatology",
    "dermatology": "Dermatology",
    "skin doctor": "Dermatology",
    "skin specialist": "Dermatology",
    "ophthalmologist": "Ophthalmology",
    "ophthalmology": "Ophthalmology",
    "optometrist": "Ophthalmology",
    "eye doctor": "Ophthalmology",
    "eye specialist": "Ophthalmology",
    "orthopedic": "Orthopedics",
    "orthopaedics": "Orthopedics",
    "orthopedics": "Orthopedics",
    "ortho": "Orthopedics",
    "bone doctor": "Orthopedics",
    "pediatrician": "Pediatrics",
    "pediatrics": "Pediatrics",
    "paediatrics": "Pediatrics",
    "child doctor": "Pediatrics",
    "child specialist": "Pediatrics",
    "neurologist": "Neurology",
    "neurology": "Neurology",
    "neuro": "Neurology",
    "ent": "ENT",
    "ear nose throat": "ENT",
    "ear, nose, and throat": "ENT",
    "gp": "General Medicine",
    "general physician": "General Medicine",
    "general practitioner": "General Medicine",
    "general medicine": "General Medicine",
    "general checkup": "General Medicine",
    "family doctor": "General Medicine",
    "physician": "General Medicine",
    "doctor": "General Medicine",
    "physio": "Physiotherapy",
    "physiotherapist": "Physiotherapy",
    "physiotherapy": "Physiotherapy",
    "physical therapy": "Physiotherapy",
    "gynecologist": "Gynecology",
    "gynaecologist": "Gynecology",
    "gynecology": "Gynecology",
    "gynaecology": "Gynecology",
    "obgyn": "Gynecology",
    "ob-gyn": "Gynecology",
    "psychiatrist": "Psychiatry",
    "psychiatry": "Psychiatry",
    "psychologist": "Psychology",
    "psychology": "Psychology",
    "therapist": "Psychology",
    "urologist": "Urology",
    "urology": "Urology",
    "gastroenterologist": "Gastroenterology",
    "gastroenterology": "Gastroenterology",
    "gastro": "Gastroenterology",
    "oncologist": "Oncology",
    "oncology": "Oncology",
    "radiology": "Radiology",
    "radiologist": "Radiology",
    "x-ray": "Radiology",
    "xray": "Radiology",
    "pathology": "Pathology",
    "lab": "Pathology",
    "blood test": "Pathology",
}

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_24H_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def resolve_timezone(tz_name: str | None, default_tz: str) -> tuple[str, ZoneInfo]:
    """Validate and resolve a requested IANA timezone, falling back to `default_tz`."""
    resolved_name = (tz_name or default_tz).strip()
    try:
        tz = ZoneInfo(resolved_name)
    except ZoneInfoNotFoundError as exc:
        raise InvalidInputError(
            f"Unsupported timezone '{resolved_name}'. Provide a valid IANA timezone "
            "such as 'Asia/Kolkata' or 'UTC'."
        ) from exc
    return resolved_name, tz


def validate_iso_date(value: str | None) -> str | None:
    """Validate that `value` is a real calendar date in `YYYY-MM-DD` format."""
    if not value:
        return None
    cleaned = value.strip()
    if not _ISO_DATE_RE.match(cleaned):
        return None
    try:
        parsed = dt_date.fromisoformat(cleaned)
    except ValueError:
        return None
    return parsed.isoformat()


def validate_iso_time(value: str | None) -> str | None:
    """Validate that `value` is a valid 24-hour time and normalize to `HH:MM`."""
    if not value:
        return None
    cleaned = value.strip()
    match = _TIME_24H_RE.match(cleaned)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def normalize_department(raw_department: str | None) -> str | None:
    """Normalize a raw department/specialty phrase to a clean canonical name."""
    if not raw_department:
        return None
    cleaned = " ".join(raw_department.strip().split())
    if not cleaned:
        return None

    lookup_key = cleaned.lower().strip(".,;:!?")
    if lookup_key in DEPARTMENT_ALIASES:
        return DEPARTMENT_ALIASES[lookup_key]

    # Preserve short all-uppercase acronyms (e.g. "ICU", "OPD")
    if cleaned.isupper() and len(cleaned) <= 5:
        return cleaned

    return cleaned.title()


def _format_field_list(fields: list[str]) -> str:
    if len(fields) == 1:
        return fields[0]
    if len(fields) == 2:
        return f"{fields[0]} and {fields[1]}"
    return f"{', '.join(fields[:-1])}, and {fields[-1]}"


def evaluate_guardrails(
    ocr_result: OCRExtractionResponse,
    entity_result: EntityExtractionResponse,
    norm_result: NormalizationResponse,
    min_confidence: float,
) -> FinalResponse:
    """Apply validation and confidence guardrails to produce the final scheduling decision."""
    valid_date = validate_iso_date(norm_result.normalized.date)
    valid_time = validate_iso_time(norm_result.normalized.time)
    canonical_department = normalize_department(entity_result.entities.department)

    missing_fields: list[str] = []
    if not canonical_department:
        missing_fields.append("department")
    if not valid_date:
        missing_fields.append("date")
    if not valid_time:
        missing_fields.append("time")

    if missing_fields:
        formatted = _format_field_list(missing_fields)
        return FinalResponse(
            appointment=None,
            status="needs_clarification",
            message=(
                f"Ambiguous or missing {formatted}. "
                f"Please specify the {formatted} to schedule the appointment."
            ),
            missing_fields=missing_fields,
        )

    low_confidence_stages: list[str] = []
    if ocr_result.confidence < min_confidence:
        low_confidence_stages.append("text extraction")
    if entity_result.entities_confidence < min_confidence:
        low_confidence_stages.append("entity extraction")
    if norm_result.normalization_confidence < min_confidence:
        low_confidence_stages.append("date/time normalization")

    if low_confidence_stages:
        stages = _format_field_list(low_confidence_stages)
        return FinalResponse(
            appointment=None,
            status="needs_clarification",
            message=(
                f"Low confidence during {stages}. "
                "Please rephrase or confirm the department, date, and time."
            ),
            missing_fields=None,
        )

    assert canonical_department is not None
    assert valid_date is not None
    assert valid_time is not None

    return FinalResponse(
        appointment=Appointment(
            department=canonical_department,
            date=valid_date,
            time=valid_time,
            tz=norm_result.normalized.tz,
        ),
        status="ok",
        message=None,
        missing_fields=None,
    )
