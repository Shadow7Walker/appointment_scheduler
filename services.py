import os
import json
from datetime import datetime
from PIL import Image
from google import genai
from google.genai import types
from typing import Union, Optional

from models import (
    OCRExtractionResponse,
    EntityExtractionResponse,
    NormalizationResponse,
    Appointment,
    FinalResponse
)

def get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set. Please set it in your .env file.")
    return genai.Client(api_key=api_key)

class AppointmentSchedulerService:
    def __init__(self):
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
    
    def step1_extract_text(self, input_data: Union[str, Image.Image]) -> OCRExtractionResponse:
        client = get_client()
        prompt = "Extract the raw text from this appointment request. If it is an image, perform OCR. Return the extracted raw text exactly as it appears. Also provide a confidence score between 0.0 and 1.0."
        
        # We use structured output
        response = client.models.generate_content(
            model=self.model_name,
            contents=[prompt, input_data] if isinstance(input_data, Image.Image) else f"{prompt}\n\nInput Text: {input_data}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=OCRExtractionResponse,
                temperature=0.0
            )
        )
        return OCRExtractionResponse.model_validate_json(response.text)

    def step2_extract_entities(self, raw_text: str) -> EntityExtractionResponse:
        client = get_client()
        prompt = f"Extract the date phrase, time phrase, and department from the following text: '{raw_text}'. If any entity is missing, leave it as null. Also provide a confidence score between 0.0 and 1.0."
        
        response = client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=EntityExtractionResponse,
                temperature=0.0
            )
        )
        return EntityExtractionResponse.model_validate_json(response.text)

    def step3_normalize_entities(self, entities: EntityExtractionResponse) -> NormalizationResponse:
        client = get_client()
        current_date = datetime.now().strftime("%Y-%m-%d")
        prompt = f"""
        Given the extracted entities: {entities.entities.model_dump_json()}
        Normalize the date and time to ISO format (YYYY-MM-DD) and 24-hour time (HH:MM) in Asia/Kolkata timezone.
        Assume today's date is {current_date} if words like 'next' or 'tomorrow' are used.
        If the date or time cannot be determined or is missing, leave them as null.
        Provide a confidence score between 0.0 and 1.0.
        """
        
        response = client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=NormalizationResponse,
                temperature=0.0
            )
        )
        return NormalizationResponse.model_validate_json(response.text)

    def process_request(self, input_data: Union[str, Image.Image]) -> dict:
        # Step 1: OCR/Text Extraction
        ocr_result = self.step1_extract_text(input_data)
        
        # Step 2: Entity Extraction
        entity_result = self.step2_extract_entities(ocr_result.raw_text)
        
        # Step 3: Normalization
        norm_result = self.step3_normalize_entities(entity_result)
        
        # Guardrail check
        if not norm_result.normalized.date or not norm_result.normalized.time or not entity_result.entities.department:
            final_res = FinalResponse(
                status="needs_clarification",
                message="Ambiguous date/time or department"
            )
            return {
                "step1_ocr": ocr_result.model_dump(),
                "step2_entities": entity_result.model_dump(),
                "step3_normalization": norm_result.model_dump(),
                "final_output": final_res.model_dump(exclude_none=True)
            }
            
        # Step 4: Final Appointment JSON
        dept = entity_result.entities.department
        if dept:
            # Simple normalization for department name
            dept = dept.capitalize()
            if dept.lower() == "dentist":
                dept = "Dentistry"
                
        final_appointment = Appointment(
            department=dept,
            date=norm_result.normalized.date,
            time=norm_result.normalized.time,
            tz=norm_result.normalized.tz
        )
        
        final_res = FinalResponse(
            appointment=final_appointment,
            status="ok"
        )
        
        return {
            "step1_ocr": ocr_result.model_dump(),
            "step2_entities": entity_result.model_dump(),
            "step3_normalization": norm_result.model_dump(),
            "final_output": final_res.model_dump(exclude_none=True)
        }
