"""Example admin-only endpoint; no public admin signup."""
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_admin
from app.db.models import Document, User
from app.db.session import get_db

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
