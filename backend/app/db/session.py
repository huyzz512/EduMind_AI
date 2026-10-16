from functools import lru_cache
from typing import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Tạo engine (pool kết nối) đúng một lần trên mỗi tiến trình."""
    url = get_settings().database_url
    if not url:
        raise RuntimeError("Thiếu DATABASE_URL. Hãy cấu hình backend/.env trước.")
    return create_engine(url, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    # Không kết nối ngay đến DB; Session tạo khi API/worker cần.
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Dependency FastAPI: mỗi request có Session riêng, đóng sau khi xong."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
