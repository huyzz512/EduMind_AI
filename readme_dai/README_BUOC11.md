# EDU MIND AI – BƯỚC 11: LOGGING, BẢO MẬT, KIỂM THỬ & XỬ LÝ LỖI

> **Phạm vi**: Bản cập nhật **sau Bước 10** cho phần FastAPI/Next.js của Phạm Quốc Đại. **Không** thay `ai_core` của Huy, không thay các migrations 0001–0005 và **không ghi đè file `.env`, `alembic.ini`, PDF uploads hoặc dữ liệu PostgreSQL**.

## 1. Chức năng bổ sung

| Hạng mục | File | Kết quả |
| --- | --- | --- |
| Request ID riêng của server | `backend/app/core/http_hardening.py` | Header `X-Request-ID` cho mỗi response; không tin ID do client gửi |
| JSON access log không lộ dữ liệu | `backend/app/core/observability.py` | Chỉ lưu `timestamp/level/event/method/route/status_code/duration_ms/request_id` |
| Log worker PDF | `backend/app/services/pdf_processing.py` | Ghi ID job, stage, mã lỗi, số trang/chunk; không log nội dung PDF |
| Rate limit login/register | `backend/app/core/rate_limit.py` | 30 yêu cầu/60 giây/IP/tiến trình mặc định; HTTP 429 + `Retry-After` |
| Xử lý lỗi an toàn | `backend/app/core/http_hardening.py` | 422 không echo input, 500 không lộ lỗi DB, stack, JWT |
| Response security headers | `backend/app/core/http_hardening.py` | `nosniff`, `no-referrer`, `DENY`, `Cache-Control: no-store` |
| Chẩn đoán cho frontend | `frontend/lib/api.ts` | Khi lỗi API, hiển thị mã yêu cầu để đối chiếu log |
| Kiểm thử bảo mật độc lập | `backend/tests/test_security_step11.py` | SQLite tạm, không chạy trên DB thật |
| Smoke test an toàn | `backend/scripts/smoke_step11.py` | Chỉ dùng GET không sửa DB/tài liệu |

**Lưu ý**: In-memory rate limit không chia sẻ giữa các worker, không thay thế cho rate limit ở reverse proxy/Redis. Chưa có kiểm thử tải (load test) thực tế. Chưa chứng nhận production security. Các bước 12 sẽ cấu hình HTTPS, quản lý secret tập trung, log rotation, giới hạn tại proxy, worker hàng đợi bền vững.

## 2. Chép mã nguồn

1. Sao lưu thư mục hiện tại `E:\java1\EduMind_AI-main` hoặc tạo nhánh Git mới.
2. Giải nén `EduMind_AI_Buoc11_Logging_Security_Testing.zip`.
3. Chép `backend/` và `frontend/` của bản vá vào **thư mục gốc dự án đã hoàn thành Bước 10**, chọn merge và so sánh các file bạn đã tự sửa.
4. **Không** thay `backend/.env`, `backend/alembic.ini`, `frontend/.env.local`, `ai_core`, `database`, `infra`, dữ liệu DB và `uploads`.

## 3. Cấu hình

Trong `backend/.env`, **giữ nguyên** `DATABASE_URL` và `JWT_SECRET_KEY` đang hoạt động. Chỉ **thêm/cập nhật**:

```dotenv
APP_VERSION="0.9.0"
LOG_LEVEL="INFO"
AUTH_RATE_LIMIT_ENABLED=true
AUTH_RATE_LIMIT_REQUESTS=30
AUTH_RATE_LIMIT_WINDOW_SECONDS=60
SLOW_REQUEST_MS=1500
```

Đây là **cấu hình phát triển**. Dùng `AUTH_RATE_LIMIT_REQUESTS` nhỏ có thể khiến nhiều lần thao tác Swagger liên tiếp trả 429; chờ theo `Retry-After` thay vì xóa DB hoặc đổi mật khẩu.

Bước 11 **không có migration mới**. Database đã hoàn thành Bước 9–10 ở revision `0005_quiz_bkt`. Không cần chạy Alembic mới chỉ để thêm logging.

## 4. Cài và chạy (Windows CMD, VS Code)

Nếu máy đã cài thư viện Bước 10, **không cần cài lại**. Nếu máy mới nhận dự án, trước tiên:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[test]"
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
```

### Terminal 1 – Docker PostgreSQL

```bat
cd /d E:\java1\EduMind_AI-main
docker compose -f infra\docker\compose.db.yml up -d
docker compose -f infra\docker\compose.db.yml ps
```

### Terminal 2 – FastAPI

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Terminal 3 – Next.js

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd run dev
```

Truy cập `http://127.0.0.1:8000/docs` và `http://127.0.0.1:3000`. Bản cập nhật không thêm giao diện mới, nhưng thông báo lỗi API trên Next.js có mã `X-Request-ID` để tra log.

## 5. Kiểm thử tự động – KHÔNG chạm PostgreSQL thật

Từ thư mục gốc dự án:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

**Kết quả đã kiểm tra trong môi trường tạo gói Bước 11**: `67 passed` (~7 giây), gồm 55 bài Bước 10 + 12 test bảo mật mới. Các test DB dùng SQLite in-memory, không gọi Gemini/BGE-M3.

Kiểm tra frontend contracts:

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
```

**Đã kiểm tra**: `10/10` contract tests (Node) đạt. Chưa kiểm tra `lint:types`/`build` hoàn chỉnh trong môi trường tạo gói vì không có npm dependencies ở đó. **Cần chạy hai lệnh này trên Windows**.

### Smoke test API đang chạy (READ-ONLY)

Mở Terminal khác, để FastAPI chạy tại 8000:

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m scripts.smoke_step11 --base-url http://127.0.0.1:8000
```

Kết quả mong đợi:

```
PASS /api/v1/health: HTTP 200 expected 200; headers=True
PASS /api/v1/auth/me: HTTP 401 expected 401; headers=True
```

Nếu muốn kiểm tra Database thực (vẫn **không ghi dữ liệu**):

```bat
..\.venv\Scripts\python.exe -m scripts.smoke_step11 --base-url http://127.0.0.1:8000 --check-db
```

`/api/v1/health/db` phải trả 200 khi PostgreSQL kết nối thành công.

## 6. Test thủ công trên Swagger

| Test ID | Cách thử | Mong đợi |
| --- | --- | --- |
| SEC-01 | GET `/api/v1/auth/me` không Authorize | 401, có header `X-Request-ID` |
| SEC-02 | Đăng nhập user thường, gọi `/api/v1/admin/overview` | 403 |
| SEC-03 | Đăng ký email sai định dạng / mật khẩu quá ngắn | 422, **không echo password** |
| SEC-04 | Thử POST login/register quá 30 lần từ cùng IP/60s | 429 + `Retry-After` (chỉ nên thử trên máy local/test) |
| SEC-05 | User B truy cập document của User A | 404 |
| SEC-06 | Upload file vượt giới hạn | 413 (trên môi trường thử nghiệm, tránh file lớn) |
| SEC-07 | Upload tệp không phải PDF | 415 |
| SEC-08 | GET `/api/v1/dashboard/me/overview` với JWT hợp lệ | 200, chỉ dữ liệu cá nhân |
| LOG-01 | GET `/api/v1/health` | JSON log có event/route/status/duration/request_id |
| LOG-02 | Đọc response headers | `X-Content-Type-Options: nosniff`, `X-Request-ID` |
| REG-01 | Chạy toàn bộ 67 bài Pytest | Passed, không thay PostgreSQL |
| REG-02 | Chạy `npm.cmd run build` trên Windows | Build thành công (chỉ xác nhận khi đã chạy) |

**Không thử các lệnh phá dữ liệu** như Alembic downgrade, `docker compose down -v`, `DELETE` trực tiếp trên CSDL đang sử dụng hoặc load test lên môi trường thật.

## 7. Cách đọc log

Ví dụ an toàn:

```json
{"timestamp":"2026-10-19T06:20:20+00:00","level":"INFO","event":"request_finished","route":"/api/v1/health","method":"GET","status_code":200,"duration_ms":1.38,"request_id":"6695850b29e54bcbadc6a9040390c770"}
```

Nếu thao tác bị lỗi, Frontend hiển thị `Mã yêu cầu: ...`. Tìm cùng `request_id` trong Terminal FastAPI. Dữ liệu log **không chứa** raw query, body, mật khẩu, Authorization/JWT, email, nội dung PDF. Log `pdf_processing_failed` chỉ có `job_id` và `error_code` an toàn.

Nếu `event=slow_request`, thời gian > ngưỡng `SLOW_REQUEST_MS`. Đây là **dấu hiệu cần điều tra**, chưa phải benchmark về hiệu năng.

## 8. Khuyến nghị trước Bước 12 – Docker deployment

1. Sử dụng HTTPS và bảo vệ private secrets; không commit `.env`, database dump hoặc uploads.
2. Dùng Redis/nginx/Traefik để giới hạn login trên nhiều worker; bật proxy trust đúng cấu hình.
3. Có job queue bền vững, log rotation và giám sát các tác vụ OCR/embedding/LLM.
4. Bổ sung kiểm thử đầu cuối PostgreSQL thực, Next.js build, phân quyền trình duyệt và phụ thuộc bảo mật `npm audit`/`pip-audit` nếu được cài.
5. Kiểm thử tải 50–100 người dùng **chỉ khi có môi trường riêng**; chưa có kết quả đo hiệu năng thực từ Bước 11.

**Kết luận**: Bước 11 bổ sung hardening và kiểm thử mà không đụng schema DB. Không tuyên bố app đã an toàn tuyệt đối hay đạt hiệu năng production.
