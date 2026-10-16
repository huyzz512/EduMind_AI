"""Kiểm tra đọc-only: kết nối DB và tên các bảng đã được Alembic tạo."""
from sqlalchemy import inspect, text
from app.db.session import get_engine


def main() -> None:
    engine = get_engine()
    with engine.connect() as connection:
        print("SELECT 1 =", connection.execute(text("SELECT 1")).scalar_one())
    tables = inspect(engine).get_table_names()
    print("Các bảng:", ", ".join(tables))
    expected = {"users", "documents", "document_pages", "source_chunks", "processing_jobs"}
    missing = expected - set(tables)
    if missing:
        raise SystemExit("Thiếu bảng: " + ", ".join(sorted(missing)))
    print("Database schema OK. Không thay đổi dữ liệu.")


if __name__ == "__main__":
    main()
