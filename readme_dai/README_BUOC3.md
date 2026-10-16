# EduMind AI — Bước 3 PostgreSQL / SQLAlchemy / Alembic

Đây là các file BỔ SUNG/CHỈNH SỬA trên Bước 2. Không thay các file `ai_core/`.

## 1. Từ thư mục gốc trong Windows CMD

```bat
cd /d E:\java1\EduMind_AI-main
copy backend\.env.example backend\.env
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
docker compose -f infra\docker\compose.db.yml up -d
docker compose -f infra\docker\compose.db.yml ps
```

> Nếu bạn đã có backend/.env được tuỳ chỉnh, KHÔNG ghi đè mà mở file và thêm DATABASE_URL.
> Nếu 5433 bận, sửa cùng lúc mapping ports và DATABASE_URL.

## 2. Chạy migration, bắt buộc từ backend

```bat
cd backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
..\.venv\Scripts\python.exe -m scripts.check_db
cd ..
```

Mong đợi `current` = `0001_initial (head)`; `check_db` liệt kê 5 bảng.

## 3. Chạy API

```bat
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --reload-dir backend --host 127.0.0.1 --port 8000
```

Địa chỉ: http://127.0.0.1:8000/docs và http://127.0.0.1:8000/api/v1/health/db

## 4. Unit test không ảnh hưởng database thật

```bat
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

SQLAlchemy `Base.metadata.create_all(engine)` CHỈ được gọi trong tests dùng SQLite in-memory. Trên PostgreSQL thật phải dùng Alembic.

## 5. Kiểm tra trong psql

```bat
docker exec -it edumind-postgres psql -U edumind_user -d edumind_db
```

Tại psql:

```sql
\dt
SELECT version_num FROM alembic_version;
SELECT extname FROM pg_extension WHERE extname='vector';
SELECT COUNT(*) FROM documents;
```

Thoát `\q`. Lệnh trên là chỉ đọc, chưa upload/sinh nội dung.

## 6. Phạm vi và cảnh báo

- 5 bảng là MVP đề xuất, chờ chốt contract với Huy.
- `users.password_hash` chỉ lưu hash; endpoint xác thực chưa làm (Bước 4).
- `documents.storage_ref` là reference opaque; upload/storage adapter chưa làm (Bước 5).
- Chưa có cột embedding vector vì cần xác minh dimension/metric/model_version. `CREATE EXTENSION vector` chỉ chuẩn bị cho Bước 7.
- Không chạy `alembic downgrade base` trên dữ liệu thật, vì các bảng sẽ bị xoá.
- Docker Compose dùng password development. Không đưa password này ra production.
- File .env đã nằm trong .gitignore của repository.
