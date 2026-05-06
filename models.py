from pydantic import BaseModel, Field
from typing import Optional, Dict

class OCRExtractionResponse(BaseModel):
    raw_text: str = Field(description="The extracted raw text from the image or text input.")
    confidence: float = Field(description="Confidence score of the extraction (0.0 to 1.0).")

class Entities(BaseModel):
    date_phrase: Optional[str] = Field(None, description="The extracted date phrase.")
    time_phrase: Optional[str] = Field(None, description="The extracted time phrase.")
    department: Optional[str] = Field(None, description="The requested department or service.")

class EntityExtractionResponse(BaseModel):
    entities: Entities
    entities_confidence: float = Field(description="Confidence score of entity extraction (0.0 to 1.0).")

class Normalized(BaseModel):
    date: Optional[str] = Field(None, description="ISO date format YYYY-MM-DD")
    time: Optional[str] = Field(None, description="Time in HH:MM format")
    tz: str = Field(default="Asia/Kolkata", description="Timezone")

class NormalizationResponse(BaseModel):
    normalized: Normalized
    normalization_confidence: float = Field(description="Confidence score of normalization (0.0 to 1.0).")

class Appointment(BaseModel):
    department: str
    date: str
    time: str
    tz: str

class FinalResponse(BaseModel):
    appointment: Optional[Appointment] = None
    status: str = Field(description="Status: 'ok' or 'needs_clarification'")
    message: Optional[str] = Field(None, description="Message to show if clarification is needed.")
