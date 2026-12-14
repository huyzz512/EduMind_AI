from uuid import uuid4

from app.db.storage_types import SourceJSON


def new_id() -> str:
    # ID chuỗi dùng được cả trong Database lẫn hợp đồng AI (document_id/chunk_id là str).
    return uuid4().hex


# PostgreSQL dùng JSONB để tìm kiếm hiệu quả; SQLite chạy unit test dùng JSON.
JSON_DATA = SourceJSON()
