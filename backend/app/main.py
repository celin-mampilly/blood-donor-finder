import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .escalation import escalation_loop
from .routers import (
    admin, alerts, analytics, auth, blood_requests, camps, donors, hospitals, respond, stock, support,
)

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(escalation_loop()) if settings.escalation_enabled else None
    yield
    if task is not None:
        task.cancel()


app = FastAPI(title="Blood Donor Finder", lifespan=lifespan)

# The deployed frontend (FRONTEND_URL, plus any extra addresses in CORS_ORIGINS) and local development
allowed_origins = [settings.frontend_url.rstrip("/")] + [
    o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(auth.users_router)
app.include_router(donors.router)
app.include_router(hospitals.router)
app.include_router(blood_requests.router)
app.include_router(admin.router)
app.include_router(analytics.router)
app.include_router(alerts.router)
app.include_router(support.router)
app.include_router(camps.router)
app.include_router(camps.donor_router)
app.include_router(respond.router)
app.include_router(stock.router)


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}