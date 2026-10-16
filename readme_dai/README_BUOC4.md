# EduMind AI — Bước 4: Xác thực JWT và phân quyền

Bản cập nhật **chỉ gồm các file mới/thay đổi**, dùng sau khi Bước 3 đã hoàn thành. **KHÔNG** chép đè `backend/.env`, `backend/alembic.ini`, `ai_core/` hoặc CSDL PostgreSQL. Các file cũ khác vẫn giữ nguyên.

## 1. Công việc đạt được

- `POST /api/v1/auth/register`: đăng ký tài khoản user, lưu Argon2id hash; không cho tự gán role admin.
- `POST /api/v1/auth/login`: form `username=email`, `password`; trả JWT HS256 hết hạn sau 30 phút mặc định.
- `GET /api/v1/auth/me`: yêu cầu Bearer token, đọc tài khoản mới nhất từ Database.
- `GET /api/v1/admin/overview`: chỉ cho tài khoản role admin.
- `GET /api/v1/documents`: chỉ trả tài liệu của người dùng đang đăng nhập.
- `GET /api/v1/documents/{document_id}`: xem tài liệu của mình; tài liệu không thuộc sở hữu trả 404.
- Migration `0002_user_role`: thêm cột role mặc định user, KHÔNG xoá bảng hoặc dữ liệu.

## 2. Các file mới và chỉnh sửa

| Đường dẫn | Công dụng |
| --- | --- |
| `backend/app/core/security.py` | Hash/verify Argon2id, ký/giải mã JWT với issuer/audience/exp |
| `backend/app/schemas/auth.py` | Validate register, định dạng UserResponse và TokenResponse |
| `backend/app/api/dependencies.py` | Middleware dependency kiểm tra JWT, trạng thái user, role admin |
| `backend/app/api/v1/endpoints/auth.py` | Register, login, me |
| `backend/app/api/v1/endpoints/documents.py` | Chặn truy cập tài liệu của tài khoản khác |
| `backend/app/api/v1/endpoints/admin.py` | Endpoint quản trị demo |
| `backend/app/api/v1/router.py` | Gắn thêm các router |
| `backend/app/core/config.py` | Thêm cấu hình JWT_SECRET_KEY, thời hạn token, phiên bản 0.3.0 |
| `backend/app/db/models/user.py` | Thêm thuộc tính role |
| `database/migrations/versions/0002_user_role.py` | Migration nối sau 0001_initial |
| `backend/pyproject.toml` | Khai báo PyJWT, Argon2, email-validator, python-multipart |
| `backend/tests/test_auth.py` | 11 test SQLite in-memory, không dùng Postgres thật |

## 3. Lệnh Windows CMD để chạy

**Trước tiên sao lưu thư mục `backend` nếu bạn đã tự chỉnh sửa các file trùng tên.** Chép/hợp nhất các file Bước 4 vào thư mục dự án.

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
```

Mở **`backend/.env` HIỆN CÓ**, KHÔNG sao chép lại `.env.example` vì sẽ mất mật khẩu DB bạn đang dùng.

- Giữ `DATABASE_URL` với mật khẩu PostgreSQL thực tế của bạn.
- Đổi `APP_VERSION="0.3.0"` (để Swagger hiện đúng phiên bản).
- Thêm `JWT_ACCESS_TOKEN_MINUTES=30`.
- Tạo **JWT secret riêng**, KHÔNG sử dụng mật khẩu PostgreSQL làm secret JWT. Lấy chuỗi từ lệnh:

```bat
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy kết quả sang dòng `JWT_SECRET_KEY="CHUOI_NGAU_NHIEN_VUA_TAO"` trong `backend/.env`. Tuyệt đối không commit `.env` hoặc chia sẻ JWT secret.

**Kiểm tra PostgreSQL khỏe:**

```bat
docker compose -f infra\docker\compose.db.yml ps
```

**Migration:** (từ thư mục backend và dùng file `alembic.ini` đã sửa được lỗi encoding ở Bước 3)

```bat
cd backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
```

Mong đợi: `0002_user_role (head)`.

**Chạy Backend:**

```bat
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Truy cập: http://127.0.0.1:8000/docs

## 4. Thử trên Swagger

1. POST `/api/v1/auth/register` → Try it out → nhập JSON:

   ```json
   {"email": "demo@example.com", "full_name": "Sinh vien demo", "password": "DemoPass2026!"}
   ```

   Thành công trả HTTP 201, `role=user`, không trả password/password_hash. Đây là ví dụ tài khoản học tập, KHÔNG phải mật khẩu DB.

2. POST `/api/v1/auth/login` → nhập theo **Form**: `username=demo@example.com`, `password=DemoPass2026!`; các trường `scope/client_id/client_secret` bỏ trống. Thành công trả `access_token`.
3. Nhấn **Authorize** góc phải Swagger → nhập email và password ở OAuth2 password form → xác nhận; Swagger tự nhận token (hoặc gọi API với `Authorization: Bearer <access_token>`).
4. GET `/api/v1/auth/me` → Execute → trả thông tin của user đang đăng nhập.
5. GET `/api/v1/documents` → ban đầu trả `[]` vì chưa có tài liệu nào được upload.
6. GET `/api/v1/admin/overview` → HTTP 403 với tài khoản thường. Đây là đúng phân quyền.

### Phân quyền admin chỉ dành cho phát triển có kiểm soát

Trong môi trường thử nghiệm cục bộ, quản trị viên database mới được quyền cấp role:

```bat
docker exec -it edumind-postgres psql -U edumind_user -d edumind_db
```

Bên trong `psql`, **chỉ nếu bạn thực sự muốn cấp admin cho tài khoản tự tạo**:

```sql
UPDATE users SET role = 'admin' WHERE email = 'demo@example.com';
SELECT email, role FROM users WHERE email = 'demo@example.com';
```

API đăng ký KHÔNG cho khách hàng tự đăng ký admin; trong sản phẩm thật việc cấp role phải có cơ chế vận hành và ghi audit.

## 5. Kiểm thử không tác động PostgreSQL

Mở terminal thứ hai từ thư mục gốc:

```bat
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Các test sẽ dùng **SQLite in-memory** và ghi dữ liệu giả, KHÔNG truy cập PostgreSQL thật. Trong môi trường thử nghiệm của bộ code này đạt **20 passed** (9 bài nền tảng + 11 bài mới).

## 6. Lỗi thường gặp

- `ModuleNotFoundError: jwt` / `argon2` / `multipart` / `email_validator`: cài lại `pip install -e ".\backend[dev]"`.
- `JWT signing is not configured` (503): thiếu hoặc quá ngắn `JWT_SECRET_KEY` trong `.env`; tạo mới bằng `secrets.token_urlsafe(48)`, restart server.
- `UndefinedColumn: users.role`: bạn quên chạy migration `upgrade head`.
- `password authentication failed`: `DATABASE_URL` không khớp mật khẩu đang dùng trong PostgreSQL. **Chỉ đổi `POSTGRES_PASSWORD` trong Compose sẽ KHÔNG thay mật khẩu của volume cũ**. Trong psql chạy `\password edumind_user` để thay tương tác, sau đó đồng bộ lại `.env`.
- `401 Unauthorized`: token thiếu, sai, hết hạn, user bị vô hiệu hóa hoặc nhập sai email/password.
- `403 Forbidden` tại `/admin/overview`: quyền user thông thường, **đây là đúng**.
- `GET /documents` trả `[]`: Bước 5 mới làm upload PDF.

## 7. Giới hạn để công bố đúng

Bước 4 là nền tảng xác thực MVP. Trước khi triển khai internet thực tế cần TLS/HTTPS, rate limiting và chống brute-force, xác minh email, password reset, quản lý phiên/logout/revocation, audit log, CSRF/Cookie strategy khi frontend dùng cookies, và quản trị tài khoản. JWT hiện không có refresh token/denylist; logout phía frontend đơn thuần xoá token được lưu tại client và chưa thu hồi token đang còn hạn.
