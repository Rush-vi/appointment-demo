import os
from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

app = FastAPI(title=os.getenv("APP_NAME", "Booking API"))

@app.get("/")
def health_check():
    return {
        "status": "running",
        "app_name": os.getenv("APP_NAME"),
        "environment": os.getenv("APP_ENV")
    }
