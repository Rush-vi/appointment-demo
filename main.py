import os
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import List, Optional
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import declarative_base, sessionmaker, Session

load_dotenv()

# 1. DATABASE CONNECTION SETUP
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./bookings.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# 2. DATABASE TABLE MODEL
class BookingDB(Base):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, index=True)
    customer_name = Column(String, nullable=False)
    customer_email = Column(String, nullable=False)
    service_name = Column(String, nullable=False)
    booking_time = Column(String, nullable=False)       # Stored strictly in UTC ISO format
    customer_timezone = Column(String, default="Asia/Kolkata")
    notes = Column(String, nullable=True)
    status = Column(String, default="CONFIRMED")

Base.metadata.create_all(bind=engine)

app = FastAPI(title=os.getenv("APP_NAME", "Booking API"))

# 3. NETWORKING & CORS MIDDLEWARE
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = round((time.time() - start_time) * 1000, 2)
    response.headers["X-Process-Time-Ms"] = str(process_time)
    return response

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 4. HELPER FUNCTIONS: TIMEZONE CONVERSION ("MOMENT" LOGIC)
def convert_local_to_utc_iso(local_time_str: str, tz_name: str) -> str:
    try:
        tz = ZoneInfo(tz_name)
        naive_dt = datetime.fromisoformat(local_time_str)
        local_dt = naive_dt.replace(tzinfo=tz)
        utc_dt = local_dt.astimezone(timezone.utc)
        return utc_dt.isoformat()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid datetime (use YYYY-MM-DDTHH:MM:SS) or invalid timezone (e.g., Asia/Kolkata)."
        )

def format_utc_to_local(utc_iso_str: str, tz_name: str) -> str:
    try:
        tz = ZoneInfo(tz_name)
        utc_dt = datetime.fromisoformat(utc_iso_str)
        if utc_dt.tzinfo is None:
            utc_dt = utc_dt.replace(tzinfo=timezone.utc)
        local_dt = utc_dt.astimezone(tz)
        return local_dt.strftime("%Y-%m-%d %I:%M %p %Z")
    except Exception:
        return utc_iso_str

# 5. PYDANTIC SCHEMAS
class BookingCreate(BaseModel):
    customer_name: str = Field(..., min_length=2, example="Rajeet Mishra")
    customer_email: str = Field(..., example="rajeet@example.com")
    service_name: str = Field(..., example="Python Consultation")
    booking_time: str = Field(..., example="2026-12-10T15:30:00")
    customer_timezone: str = Field(default="Asia/Kolkata", example="Asia/Kolkata")
    notes: Optional[str] = Field(default=None, example="Discuss API deployment")

class BookingUpdate(BaseModel):
    booking_time: Optional[str] = Field(default=None, example="2026-12-11T18:00:00")
    customer_timezone: Optional[str] = Field(default=None, example="Asia/Kolkata")
    notes: Optional[str] = Field(default=None, example="Rescheduled")
    status: Optional[str] = Field(default=None, example="RESCHEDULED")

class BookingResponse(BaseModel):
    id: int
    customer_name: str
    customer_email: str
    service_name: str
    booking_time_utc: str
    booking_time_local: str
    customer_timezone: str
    notes: Optional[str] = None
    status: str

def build_response(record: BookingDB) -> BookingResponse:
    tz = record.customer_timezone or "Asia/Kolkata"
    return BookingResponse(
        id=record.id,
        customer_name=record.customer_name,
        customer_email=record.customer_email,
        service_name=record.service_name,
        booking_time_utc=record.booking_time,
        booking_time_local=format_utc_to_local(record.booking_time, tz),
        customer_timezone=tz,
        notes=record.notes,
        status=record.status
    )

@app.get("/")
def health_check():
    return {
        "status": "running",
        "app_name": os.getenv("APP_NAME"),
        "environment": os.getenv("APP_ENV")
    }

# CREATE BOOKING WITH UTC CONVERSION & 409 CONFLICT CHECK
@app.post("/bookings", response_model=BookingResponse, status_code=201)
def create_booking(booking: BookingCreate, db: Session = Depends(get_db)):
    utc_iso = convert_local_to_utc_iso(booking.booking_time, booking.customer_timezone)

    # Prevent double-booking at the exact same UTC timestamp
    duplicate = db.query(BookingDB).filter(BookingDB.booking_time == utc_iso).first()
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="Conflict: Another customer already booked this exact time slot."
        )

    new_record = BookingDB(
        customer_name=booking.customer_name,
        customer_email=booking.customer_email,
        service_name=booking.service_name,
        booking_time=utc_iso,
        customer_timezone=booking.customer_timezone,
        notes=booking.notes,
        status="CONFIRMED"
    )
    db.add(new_record)
    db.commit()
    db.refresh(new_record)
    return build_response(new_record)

@app.get("/bookings", response_model=List[BookingResponse])
def get_all_bookings(db: Session = Depends(get_db)):
    records = db.query(BookingDB).all()
    return [build_response(r) for r in records]

@app.patch("/bookings/{booking_id}", response_model=BookingResponse)
def update_booking(booking_id: int, updates: BookingUpdate, db: Session = Depends(get_db)):
    record = db.query(BookingDB).filter(BookingDB.id == booking_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Booking ID not found")

    tz_to_use = updates.customer_timezone or record.customer_timezone or "Asia/Kolkata"
    if updates.customer_timezone is not None:
        record.customer_timezone = updates.customer_timezone
    if updates.booking_time is not None:
        record.booking_time = convert_local_to_utc_iso(updates.booking_time, tz_to_use)
    if updates.notes is not None:
        record.notes = updates.notes
    if updates.status is not None:
        record.status = updates.status

    db.commit()
    db.refresh(record)
    return build_response(record)

@app.delete("/bookings/{booking_id}")
def delete_booking(booking_id: int, db: Session = Depends(get_db)):
    record = db.query(BookingDB).filter(BookingDB.id == booking_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Booking ID not found")

    db.delete(record)
    db.commit()
    return {"message": f"Booking {booking_id} has been deleted"}
