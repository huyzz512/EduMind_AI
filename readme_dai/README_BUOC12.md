# BƯỚC 12 — TRIỂN KHAI EDU MIND AI BẰNG DOCKER COMPOSE

> Bản cập nhật **chỉ chứa các file triển khai**. Chép các file đúng đường dẫn vào **dự án Bước 11 đầy đủ** (`ai_core/`, `backend/`, `database/`, `frontend/` phải có). Không dùng ZIP này độc lập thay dự án.
>
> Mục tiêu: chạy demo trên **Windows + Docker Desktop / WSL2**, KHÔNG phải cấu hình production public-Internet hoàn chỉnh.

## 1. File mới, chỉnh sửa

| File | Mục đích |
|---|---|
| `infra/docker/compose.full.yml` | 4 service: `postgres`, `migrate`, `backend`, `frontend` |
| `infra/docker/backend.Dockerfile` | Đóng gói FastAPI + AI Core, chạy với user thường |
| `infra/docker/frontend.Dockerfile` | Build Next.js trên Node 22 và chạy production server |
| `frontend/next.config.ts` | Next rewrites `/api/v1/*` đến FastAPI trong mạng nội bộ Docker |
| `.env.docker.example` | Tên biến môi trường; KHÔNG chứa thông tin đăng nhập thật |
| `.dockerignore` | Ngăn chép `.env`, PDF riêng tư, model, caches vào image |
| `tools/validate_docker_env.py` | Kiểm tra độ dài/ký tự mật khẩu mà không in bí mật |
| `tools/smoke_docker.py` | Kiểm tra HTTP, kết nối PostgreSQL và API proxy (chỉ đọc) |
| `tools/test_step12.py` | Kiểm thử cấu hình bằng Python offline |

Không cần migration mới: dùng tiếp `database/migrations/versions/0001_...` tới `0005_quiz_bkt`.

## 2. Chuẩn bị trên Windows (CMD trong VS Code)

Cần: **Docker Desktop đang chạy Linux containers** (WSL2); **Python 3** để chạy tiện ích kiểm tra; mạng để Docker tải base images và npm/pip packages trong build.

```bat
cd /d E:\java1\EduMind_AI-main
copy .env.docker.example .env.docker
```

Tạo hai secret KHÁC NHAU (mỗi lệnh in một chuỗi mới):

```bat
python -c "import secrets; print(secrets.token_urlsafe(32))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Mở `.env.docker`, thay `POSTGRES_PASSWORD` bằng chuỗi thứ nhất, `JWT_SECRET_KEY` bằng chuỗi thứ hai. KHÔNG dùng mật khẩu ví dụ 123456780 trong cấu hình deployment. Mật khẩu Postgres phải chỉ gồm ký tự `[A-Za-z0-9_-]` vì Compose tạo URL kết nối từ biến này. Không đưa `.env.docker` lên Git hay gửi cho người khác.

Kiểm tra cấu hình (không xuất mật khẩu):

```bat
python tools\validate_docker_env.py
```

Kết quả đúng: `OK: Docker environment variables validated (values hidden).`

## 3. Lần chạy đầu tiên

Từ **thư mục gốc** `EduMind_AI-main`:

```bat
docker info
docker compose --env-file .env.docker -f infra\docker\compose.full.yml config --quiet
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --build
```

Compose sẽ: (1) tải/start pgvector PostgreSQL; (2) chạy `alembic upgrade head`; (3) khởi chạy Uvicorn; (4) khởi chạy Next.js. Lần đầu mất thời gian do pip/npm. Chờ các service `healthy`.

```bat
docker compose --env-file .env.docker -f infra\docker\compose.full.yml ps
docker compose --env-file .env.docker -f infra\docker\compose.full.yml logs --tail=60 migrate
docker compose --env-file .env.docker -f infra\docker\compose.full.yml logs --tail=60 backend
```

Địa chỉ:
- **Website:** http://127.0.0.1:3000
- **Swagger:** http://127.0.0.1:8000/docs (chỉ hiện khi `ENVIRONMENT=development`)
- **Database health qua website:** http://127.0.0.1:3000/api/v1/health/db

Trong trình duyệt, Frontend gửi `/api/v1/*` cùng origin đến Next; Next chuyển sang `http://backend:8000` nội bộ. Không cấu hình URL container vào trình duyệt. Nếu thay đổi `NEXT_PUBLIC_API_BASE_URL`, phải **build lại image**.

Kiểm thử nhẹ không tạo/sửa dữ liệu:

```bat
python tools\smoke_docker.py
```

Nếu không có Python trên máy người nhận, có thể mở `/api/v1/health` và `/api/v1/health/db` trên trình duyệt để kiểm tra bằng tay.

## 4. Chạy, dừng và cập nhật

**Chạy lại** sau lần đầu:

```bat
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d
```

**Dừng** nhưng giữ nguyên database và PDF:

```bat
docker compose --env-file .env.docker -f infra\docker\compose.full.yml down
```

**Khi có code mới**, build lại:

```bat
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --build
```

**Không dùng `down -v`**, vì tùy chọn này xóa named volumes `postgres_data` và `uploads_data` của bản Compose mới. `docker system prune --volumes` cũng có thể xóa dữ liệu không sử dụng.

## 5. Kiểm thử/tìm lỗi

```bat
python -m unittest discover -s tools -p "test_step12.py" -v
docker compose --env-file .env.docker -f infra\docker\compose.full.yml logs -f --tail=80 backend
docker compose --env-file .env.docker -f infra\docker\compose.full.yml logs --tail=80 frontend
```

Nếu `migrate` lỗi, kiểm tra `docker compose ... logs migrate`. Backend phụ thuộc migration thành công. Nếu build frontend lỗi, xem log Docker build; không kết luận đã thành công chỉ vì container PostgreSQL chạy.

Khi cổng `3000` hoặc `8000` bị chiếm, tắt tiến trình `npm run dev` và `uvicorn` cũ trên host rồi chạy lại. Nếu bạn đang chạy PostgreSQL cũ ở cổng `5433`, không cần tắt nó vì bản Compose này không công khai cổng PostgreSQL.

## 6. Quan trọng: Database cũ của Bước 3–11

**Compose mới dùng named volume riêng**, không tự kết nối hoặc di chuyển dữ liệu trong container `edumind-postgres` thuộc `compose.db.yml` cũ. Nếu chạy ngay sau khi ghép file, bạn sẽ thấy **database mới, trống**; dữ liệu trước đó vẫn còn trong hệ thống Docker cũ nếu chưa xóa volume.

- Muốn hệ thống mới: cứ `up -d --build`, đăng ký tài khoản mới, upload PDF mới.
- Muốn giữ **dữ liệu cũ**: sao lưu `pg_dump` từ PostgreSQL cũ và lưu cả `backend/uploads/`, sau đó khôi phục vào database/volume của hệ thống mới **trước khi bắt đầu dùng**. Không trộn hai database và không chạy lệnh xóa volume cũ. Có thể cần dừng các dịch vụ và phục hồi có kiểm soát tùy phiên bản schema; nên sao lưu trước mọi thao tác.
- Thay đổi `POSTGRES_PASSWORD` **sau khi volume đã tồn tại** không tự đổi mật khẩu tài khoản trong PostgreSQL. Hãy thay mật khẩu bằng SQL/psql và cập nhật cấu hình cùng lúc.

## 7. Giới hạn và hướng nâng cấp production

Đây là **deployment local demo**, không đưa thẳng lên Internet:
- `.env.docker` dùng fixture AI (`EMBEDDING_MODE=fixture_test`, `LLM_MODE=fixture_test`) để minh họa luồng, **không phải BGE-M3/Gemini thật**.
- Nếu dùng BGE-M3 thật, phải cung cấp model weights, mount vào container, cài optional dependencies, cấu hình phiên bản model + GPU/CPU. Không nhúng trọng số/model/key vào source hoặc image.
- BackgroundTasks xử lý PDF trong tiến trình FastAPI, chưa có queue/worker bền vững; server restart giữa job có thể làm job dở dang.
- Giới hạn đăng nhập trong RAM dùng peer IP; do Next proxy, nhiều người dùng có thể cùng bị giới hạn. Production cần rate limiting phân tán qua trusted reverse proxy/Redis.
- Chưa có HTTPS/TLS, reverse proxy public, bảo vệ bí mật bằng secret manager, backup tự động, giám sát tập trung, quét lỗ hổng dependency hoàn chỉnh.
- Backend và frontend chỉ publish loopback `127.0.0.1`, PostgreSQL không mở ra host. Đây là chủ đích để không công khai môi trường demo.
- Bảo đảm `npm audit` và bộ test bảo mật được xem xét trước khi triển khai thực tế.

## 8. Checklist nghiệm thu

1. `docker compose ... config --quiet` không báo lỗi.
2. `docker compose ... ps`: postgres, backend, frontend healthy; migrate exited code 0.
3. `python tools\smoke_docker.py` → 5 kiểm tra PASS.
4. Đăng ký/đăng nhập, upload PDF, xem pages/chunks thành công.
5. Lập chỉ mục vector/chạy học liệu trong chế độ fixture, chấp nhận kết quả chỉ là mô phỏng.
6. Làm Quiz → nộp bài → Dashboard có dữ liệu.
7. `docker compose ... down` rồi `up -d` → dữ liệu người dùng và PDF vẫn còn.

## 9. Hướng dẫn gửi cho người khác

Gửi source dự án (ai_core/backend/frontend/database/infra/tools), kèm `.env.docker.example`, `.dockerignore`, Dockerfiles/Compose, README. **KHÔNG gửi** `.env.docker`, `.venv`, `node_modules`, `.next`, dữ liệu cá nhân, khoá API hoặc PDF thương mại. Người nhận tạo secret riêng theo mục 2, rồi chỉ cần `up -d --build`.
