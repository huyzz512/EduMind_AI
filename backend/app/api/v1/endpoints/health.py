from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.session import get_engine
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(tags=["System"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Kiểm tra API đã chạy; KHÔNG cần database ở endpoint này."""
    settings = get_settings()
    return HealthResponse(service=settings.app_name, version=settings.app_version)


@router.get("/health/db", response_model=DatabaseHealthResponse)
def database_health(engine: Engine = Depends(get_engine)) -> DatabaseHealthResponse:
    """Kiểm tra PostgreSQL bằng SELECT 1, không thêm/sửa/xoá dữ liệu."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        # Không trả URL/password database hay stack trace ra trình duyệt.
        raise HTTPException(status_code=503, detail="Database is unavailable") from None
    return DatabaseHealthResponse()
