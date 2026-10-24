from uuid import uuid4

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB


def new_id() -> str:
    # ID chuỗi dùng được cả trong Database lẫn hợp đồng AI (document_id/chunk_id là str).
    return uuid4().hex


# PostgreSQL dùng JSONB để tìm kiếm hiệu quả; SQLite chạy unit test dùng JSON.
JSON_DATA = JSON().with_variant(JSONB(), "postgresql")
