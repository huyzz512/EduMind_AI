# Alembic migrations — nguồn duy nhất thay đổi schema

Chạy từ thư mục `backend/` bằng `python -m alembic -c alembic.ini upgrade head`.
Không chạy `Base.metadata.create_all()` trên PostgreSQL thật để tránh lệch lịch sử Alembic.
Tập tin `0001_initial.py` là bản schema khởi đầu (đề xuất, chờ hai thành viên chốt hợp đồng AI).
