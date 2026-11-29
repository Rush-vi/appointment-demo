import os
import time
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
    booking_time = Column(String, nullable=False)
    notes = Column(String, nullable=True)
    status = Column(String, default="CONFIRMED")

Base.metadata.create_all(bind=engine)

app = FastAPI(title=os.getenv("APP_NAME", "Booking API"))

# 3. NETWORKING & CORS MIDDLEWARE
allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:8000",
    "*"  # Allows any frontend during interview demos; restrict to exact domains in strict production
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],   # Allows GET, POST, PATCH, DELETE, OPTIONS
    allow_headers=["*"],   # Allows Authorization, Content-Type, etc.
)

# Custom HTTP Header Middleware: Measures exact server processing time per request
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

# 4. PYDANTIC SCHEMAS
class BookingCreate(BaseModel):
    customer_name: str = Field(..., min_length=2, example="Amit Verma")
    customer_email: str = Field(..., example="amit@example.com")
    service_name: str = Field(..., example="Python Consultation")
    booking_time: str = Field(..., example="2026-12-05T15:00:00")
    notes: Optional[str] = Field(default=None, example="Need help with APIs")

class BookingUpdate(BaseModel):
    booking_time: Optional[str] = Field(default=None, example="2026-12-06T17:00:00")
    notes: Optional[str] = Field(default=None, example="Rescheduled to evening")
    status: Optional[str] = Field(default=None, example="RESCHEDULED")

class BookingResponse(BaseModel):
    id: int
    customer_name: str
    customer_email: str
    service_name: str
    booking_time: str
    notes: Optional[str] = None
    status: str

    class Config:
        from_attributes = True

@app.get("/")
def health_check():
    return {
        "status": "running",
        "app_name": os.getenv("APP_NAME"),
        "environment": os.getenv("APP_ENV")
    }

@app.post("/bookings", response_model=BookingResponse, status_code=201)
def create_booking(booking: BookingCreate, db: Session = Depends(get_db)):
    new_record = BookingDB(
        customer_name=booking.customer_name,
        customer_email=booking.customer_email,
        service_name=booking.service_name,
        booking_time=booking.booking_time,
        notes=booking.notes,
        status="CONFIRMED"
    )
    db.add(new_record)
    db.commit()
    db.refresh(new_record)
    return new_record

@app.get("/bookings", response_model=List[BookingResponse])
def get_all_bookings(db: Session = Depends(get_db)):
    return db.query(BookingDB).all()

@app.patch("/bookings/{booking_id}", response_model=BookingResponse)
def update_booking(booking_id: int, updates: BookingUpdate, db: Session = Depends(get_db)):
    record = db.query(BookingDB).filter(BookingDB.id == booking_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Booking ID not found")

    if updates.booking_time is not None:
        record.booking_time = updates.booking_time
    if updates.notes is not None:
        record.notes = updates.notes
    if updates.status is not None:
        record.status = updates.status

    db.commit()
    db.refresh(record)
    return record

@app.delete("/bookings/{booking_id}")
def delete_booking(booking_id: int, db: Session = Depends(get_db)):
    record = db.query(BookingDB).filter(BookingDB.id == booking_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Booking ID not found")

    db.delete(record)
    db.commit()
    return {"message": f"Booking {booking_id} has been deleted"}
