import os
from typing import List, Optional
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel, Field

load_dotenv()

app = FastAPI(title=os.getenv("APP_NAME", "Booking API"))

# Temporary in-memory list (we will upgrade this to a real SQL database on Day 4)
bookings_db = []

# 1. INPUT SCHEMA: Strict validation rules for incoming customer data
class BookingCreate(BaseModel):
    customer_name: str = Field(..., min_length=2, example="Amit Verma")
    customer_email: str = Field(..., example="amit@example.com")
    service_name: str = Field(..., example="Python Consultation")
    booking_time: str = Field(..., example="2026-12-05T15:00:00")
    notes: Optional[str] = Field(default=None, example="Need help with APIs")

# 2. OUTPUT SCHEMA: Exact structure returned to the client
class BookingResponse(BaseModel):
    id: int
    customer_name: str
    customer_email: str
    service_name: str
    booking_time: str
    notes: Optional[str] = None
    status: str

@app.get("/")
def health_check():
    return {
        "status": "running",
        "app_name": os.getenv("APP_NAME"),
        "environment": os.getenv("APP_ENV")
    }

# CREATE A BOOKING (HTTP POST -> returns 201 Created)
@app.post("/bookings", response_model=BookingResponse, status_code=201)
def create_booking(booking: BookingCreate):
    new_record = {
        "id": len(bookings_db) + 1,
        "customer_name": booking.customer_name,
        "customer_email": booking.customer_email,
        "service_name": booking.service_name,
        "booking_time": booking.booking_time,
        "notes": booking.notes,
        "status": "CONFIRMED"
    }
    bookings_db.append(new_record)
    return new_record

# READ ALL BOOKINGS (HTTP GET -> returns 200 OK)
@app.get("/bookings", response_model=List[BookingResponse])
def get_all_bookings():
    return bookings_db
