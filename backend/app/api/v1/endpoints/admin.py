"""Example admin-only endpoint; no public admin signup."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.models import Document, User
from app.db.session import get_db
from app.core.config import Settings, get_settings
from app.services.ai_usage_report import build_report

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/overview")
def overview(
    _admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, int]:
    # Demonstrate role protection; later expand dashboard separately.
    return {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "documents": db.scalar(select(func.count()).select_from(Document)) or 0,
    }


@router.get("/ai-usage")
def ai_usage(_admin: Annotated[User, Depends(require_admin)],
             db: Annotated[Session, Depends(get_db)],
             settings: Annotated[Settings, Depends(get_settings)],
             days: Annotated[int, Query(ge=1, le=90)] = 7) -> dict:
    # Aggregates only: no prompts, private answer keys, user identifiers or raw traces.
    return build_report(db, days=days, prices=settings.ai_usage_prices_usd)
