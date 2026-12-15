import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import RELEASE_CHECK_SECONDS
from app.database import Base, SessionLocal, engine, get_db
from app.routers import admissions, assistant, auth, beds, family, patients, triage
from app.services.beds import release_expired_reservations

log = logging.getLogger("bedsystem")


def _release_once() -> None:
    with SessionLocal() as db:
        released = release_expired_reservations(db)
        if released:
            log.info("Released %s expired bed reservation(s)", released)


async def _release_loop() -> None:
    """Every few seconds, free beds whose patient did not arrive in time.
    (The bed board and slip endpoints ALSO do this check, so it stays correct
    even if the server was asleep, as free hosting plans often are.)"""
    while True:
        await asyncio.sleep(RELEASE_CHECK_SECONDS)
        try:
            await asyncio.to_thread(_release_once)
        except Exception:
            log.exception("Background release failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)   # creates any missing tables
    task = asyncio.create_task(_release_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Smart Hospital Bed Management", version="0.4.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(assistant.router)
app.include_router(patients.router)
app.include_router(triage.router)
app.include_router(admissions.router)
app.include_router(beds.router)
app.include_router(family.router)


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)):
    """Quick check that the server and database are both alive."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}
