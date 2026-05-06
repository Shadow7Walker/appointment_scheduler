from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
import io
import webbrowser
import threading
from contextlib import asynccontextmanager
from PIL import Image
from dotenv import load_dotenv

from services import AppointmentSchedulerService

# Load environment variables from .env file
load_dotenv()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open browser after a slight delay to ensure the server is up
    url = "http://127.0.0.1:8000/docs"
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    yield

app = FastAPI(
    title="AI-Powered Appointment Scheduler Assistant",
    description="Backend service that parses natural language or document-based appointment requests and converts them into structured scheduling data.",
    version="1.0.0",
    lifespan=lifespan
)

scheduler_service = AppointmentSchedulerService()

class TextRequest(BaseModel):
    text: str

@app.post("/api/v1/schedule/text", summary="Process a text-based appointment request")
async def schedule_text(request: TextRequest):
    """
    Process a typed natural language appointment request.
    Example: "Book dentist next Friday at 3pm"
    """
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")
    
    try:
        result = scheduler_service.process_request(request.text)
        return JSONResponse(content=result)
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"An error occurred during processing: {str(e)}")

@app.post("/api/v1/schedule/image", summary="Process an image-based appointment request")
async def schedule_image(file: UploadFile = File(...)):
    """
    Process a scanned note or photo of an appointment request.
    Supported formats: JPEG, PNG
    """
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File provided is not an image.")
    
    try:
        contents = await file.read()
        image = Image.open(io.BytesIO(contents))
        
        result = scheduler_service.process_request(image)
        return JSONResponse(content=result)
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"An error occurred during processing: {str(e)}")

@app.get("/", summary="Root Endpoint")
def read_root():
    return {"message": "Welcome to the AI-Powered Appointment Scheduler API. Visit /docs for Swagger UI."}
