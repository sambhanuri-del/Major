"""Local readiness probe without personal data."""
from fastapi import APIRouter, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.tables import Resident

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict[str, str | int]:
    """Check SQLite connectivity and report synthetic cohort size."""
    with Session(request.app.state.db.engine) as session:
        return {"status": "ok", "synthetic_population": session.scalar(
            select(func.count()).select_from(Resident)) or 0}
