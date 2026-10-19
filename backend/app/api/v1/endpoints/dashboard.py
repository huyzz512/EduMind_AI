"""Read-only personal progress endpoint protected by the existing JWT dependency."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.dependencies import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard import get_student_dashboard

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/me/overview", response_model=DashboardResponse)
def my_overview(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    recent_limit: Annotated[int, Query(ge=1, le=30)] = 12,
) -> DashboardResponse:
    # Ignore client-supplied user IDs: scope EVERYTHING to user.id from JWT.
    return get_student_dashboard(db, user_id=user.id, recent_limit=recent_limit)
