# 02 · Cài đặt và vận hành

[Mục lục](README.md) · [Kiểm thử/sự cố](06_KIEM_THU_VA_XU_LY_SU_CO.md)

## 1. Chuẩn bị

Python **3.11 trở lên** theo `pyproject.toml`; Node **22** theo Dockerfile frontend; PostgreSQL có pgvector; Docker Compose nếu chạy container. Các lệnh sau không yêu cầu kích hoạt virtualenv trong PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ./ai_core -e './backend[dev]'
Push-Location frontend
npm.cmd ci
Pop-Location
```

`npm ci` dùng lockfile hiện có. Nếu checkout không có lockfile, dùng `npm install` và review lockfile mới. Embedding thật cần dependency và weights phù hợp; extra được khai báo trong Core là `embedding`, không tự tải model trong bước test mặc định.

## 2. Cấu hình local

Tạo `backend/.env` từ [mẫu backend](../backend/.env.example) nếu chưa có; giữ cấu hình đang dùng nếu file đã tồn tại. Không chép đè secret bằng mẫu.

| Biến | Ý nghĩa |
| --- | --- |
| `DATABASE_URL` | URL PostgreSQL đúng môi trường; không có DB mặc định |
| `JWT_SECRET_KEY` | Khóa ký riêng, tối thiểu 32 ký tự; khác mật khẩu PostgreSQL |
| `CORS_ORIGINS` | Các origin frontend được phép, gồm host/port thực tế |
| `UPLOAD_DIR` | Nơi lưu PDF riêng tư, API/worker phải truy cập được cùng dữ liệu |
| `EMBEDDING_MODE`, `LLM_MODE` | `disabled`, `fixture_test`, `real_model`; chọn tường minh |
| `BGE_MODEL_PATH`, `BGE_MODEL_REVISION`, `BGE_DEVICE` | Weights embedding local và identity của index |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL` | Provider LLM chỉ cấu hình ở backend |
| `AUTH_RATE_LIMIT_REDIS_URL` | Redis dùng chung bộ đếm auth; local limiter dùng cho phát triển khi không cấu hình URL |

Ví dụ URL theo cấu trúc, phải thay placeholder trước khi dùng:

```dotenv
DATABASE_URL=postgresql+psycopg://<user>:<password>@127.0.0.1:<port>/<database>
```

Local và Docker full dùng **cùng** PostgreSQL `edumind_db`: local qua `127.0.0.1:5433`, container qua `postgres:5432`. `compose.db.yml` kế thừa cùng service, project `edumind-ai` và volume `postgres_data` của compose full. Secret PostgreSQL lấy từ `.env.docker`; điền cùng mật khẩu vào `backend/.env`, không hardcode mật khẩu trong Compose.

Tạo hoặc cập nhật `frontend/.env.local` bằng trình soạn thảo:

```dotenv
NEXT_PUBLIC_API_BASE_URL=/api/v1
BACKEND_INTERNAL_URL=http://127.0.0.1:8000
```

Browser gọi cùng origin qua Next rewrite. `NEXT_PUBLIC_*` được đóng vào bundle lúc build; thay biến này cần build lại. Không đưa key LLM/JWT/DB vào các biến public.

## 3. Chạy local

Terminal API, từ repo root:

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Terminal frontend, từ repo root:

```powershell
Set-Location frontend
npm.cmd run dev
```

Mở `http://127.0.0.1:3000`, Swagger `http://127.0.0.1:8000/docs`. Giữ nhất quán hostname khi dùng cookie/origin.

Worker local, mỗi lệnh ở một terminal, bắt đầu trong `backend/`:

```powershell
..\.venv\Scripts\python.exe -m app.workers.pdf
```

```powershell
..\.venv\Scripts\python.exe -m app.workers.v2
```

PDF có fast-start bằng background task khi bật `PDF_BACKGROUND_TASKS_ENABLED`; worker độc lập phục hồi các job đã lưu. V2 cần các flag tương ứng: `AI_PIPELINE_V2_ENABLED`, `AI_V2_QUEUE_ENABLED`, `AI_V2_PREPARATION_ENABLED`, `AI_V2_GENERATION_ENABLED`, `AI_V2_QA_ENABLED`. Chỉ bật các giai đoạn đã cấu hình model/worker; QA còn cần reranker path/revision hợp lệ theo config. Bật flag không tự cấu hình model.

## 4. Docker full stack

Tạo `.env.docker` từ [mẫu](../.env.docker.example) nếu chưa có, điền cấu hình môi trường. Compose full là demo local, không phải cấu hình internet production đã được harden đầy đủ.

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml config --quiet
docker compose --env-file .env.docker -f infra/docker/compose.full.yml build migrate frontend
docker compose --env-file .env.docker -f infra/docker/compose.full.yml up -d
```

Service `migrate` build image backend dùng chung và chạy Alembic trước API/worker. Không dùng lệnh build `backend` từ hotfix cũ vì build definition nằm ở `migrate`.

V2 worker thuộc profile riêng:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 up -d
```

Đổi cờ môi trường, image hoặc cấu hình cần cập nhật đúng cả API/worker. Weights ở `models/` được mount read-only; PDF bind-mount cùng `backend/uploads`. PostgreSQL dùng chung được publish tại 127.0.0.1:5433 cho API/worker local; không có database demo thứ hai.

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml ps
docker compose --env-file .env.docker -f infra/docker/compose.full.yml logs --since=10m backend pdf-worker
docker compose --env-file .env.docker -f infra/docker/compose.full.yml stop
```

`stop` giữ dữ liệu. Không dùng `down -v` như một bước sửa lỗi mặc định; không sửa/xóa version Alembic hoặc volume để bỏ qua migration.

## 5. Một cổng web, một database và kho PDF dùng chung

Điểm truy cập duy nhất cho người dùng: **http://127.0.0.1:3000**. Trình duyệt gọi `/api/v1`; Next proxy tới API nội bộ `127.0.0.1:8000` khi chạy local hoặc `backend:8000` trong Docker. CORS chỉ cho localhost/127.0.0.1 cổng3000. Không khởi chạy phiên riêng ở3001/8001.

Database chuẩn là **edumind_db** của service `edumind-ai-postgres-1`, volume hiện hữu `edumind-ai_postgres_data`. Local/API/workers/tools cùng trỏ qua `127.0.0.1:5433`; Docker dùng chính service đó qua `postgres:5432`. Bản PostgreSQL local cũ `edumind-postgres` đã dừng, dữ liệu cũ vẫn còn trong volume/sao lưu.

Ngày12/12/2026 đã sao lưu ba nguồn, hợp nhất **10 tài khoản/14 tài liệu**, kiểm tra checksum của cả14 PDF. Theo lựa chọn của người dùng, tài khoản/email trùng được quy về **ID, hash mật khẩu và quyền của tài khoản Docker cổng3000**; không cộng hoặc tính lại xác suất BKT. Các identity mới còn lại và lịch sử được giữ. Migration canonical lên `0015_community_library`.

Tất cả PDF được phục vụ từ **backend/uploads**: config local `UPLOAD_DIR=backend/uploads` được resolve theo repo root, không phụ thuộc terminal đang ở thư mục nào; Docker bind-mount đúng thư mục host này vào `/app/backend/uploads`. Không dùng volume upload riêng cho một phiên khác. Snapshot DB/PDF/env riêng tư trước hợp nhất nằm ở `tmp/unify-3000-backup/`; không commit hoặc xóa trước khi đối chiếu dữ liệu.

Khởi chạy local từ repo root, PowerShell:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.db.yml up -d
.\.venv\Scripts\python.exe tools/run_local.py start --build
```

Lệnh trên migrate database hiện hành, build đúng proxy, rồi chạy API8000, PDF worker, V2 worker và frontend3000. Key/model/flags lấy từ cùng `backend/.env`; script không sửa secret hoặc tạo database khác. Nếu chỉ khởi động lại sau sửa code/cấu hình:

```powershell
.\.venv\Scripts\python.exe tools/run_local.py restart --build
.\.venv\Scripts\python.exe tools/smoke_docker.py
```

`status` xem trạng thái; `stop` dừng đúng PID/command line của phiên local, giữ PostgreSQL và PDF. Log ở `tmp/local-runtime/`. Chạy API/worker/frontend local hoặc Docker full luân phiên trên cùng cổng; dừng ứng dụng local trước khi dùng full Docker, giữ service PostgreSQL. Compose full cũng dùng database/host upload này; không dùng `down -v` hoặc `--remove-orphans` để giải phóng cổng.

Nếu chạy từng terminal thay cho launcher: từ `backend/`, lần lượt dùng `..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`, `..\.venv\Scripts\python.exe -m app.workers.pdf`, `..\.venv\Scripts\python.exe -m app.workers.v2`; từ `frontend/` dùng `npm.cmd run dev` (3000). Dừng launcher trước để tránh trùng tiến trình.

Smoke/integration kiểm tra qua cổng3000 và nguồn dữ liệu chung. Unit tests vẫn dùng fixture/transaction cô lập như hiện có để không xóa hoặc làm hỏng database người dùng; không trỏ các fixture tạo/xóa schema vào edumind_db.

Cấu hình AI local thật hiện giữ model snapshot `gpt-4o-mini-2024-07-18`, BGE/reranker CPU pin revisions và semantic review theo vòng thử API trước. Khi đổi `.env`, restart cả API/V2 worker. Các hạn chế summary nhiều chương/Mindmap của Core vẫn ghi ở [07](07_BAN_GIAO_HUY.md), không sửa thuật toán hoặc ngưỡng để che lỗi. Báo cáo API trước hợp nhất ở [06](06_KIEM_THU_VA_XU_LY_SU_CO.md) là mốc lịch sử, không phải cấu hình khởi chạy hiện tại.

## 6. Cấu hình đã được duyệt sau đánh giá web

Đã đổi mật khẩu PostgreSQL yếu sang mật khẩu ngẫu nhiên mạnh, kiểm tra kết nối mới và cập nhật đồng bộ `backend/.env`/`.env.docker`; giữ volume và dữ liệu. OpenAI API key và JWT secret không đổi theo chỉ định. Kiểm tra cấu hình thực cho thấy JWT dài 96 ký tự và khác mật khẩu DB; đánh giá cho rằng chúng dùng chung mật khẩu không đúng với trạng thái hiện tại. Hai file env thật bị Git ignore; không chép nội dung vào báo cáo.

Local có PDF worker riêng nên `PDF_BACKGROUND_TASKS_ENABLED=false`. Docker và local đồng bộ cờ V2/preparation/generation/QA/semantic review, model snapshot và revisions; đường dẫn BGE/reranker ở Docker tương ứng `/models/...`. Model không được tự download khi khởi chạy. Redis trống ở local là đường PostgreSQL polling hợp lệ; Docker dùng Redis nội bộ. Auth limiter local phù hợp một API instance; triển khai nhiều instance cần shared limiter Redis.

Admin đã được cấu hình giá ước tính cho alias và snapshot GPT-4o mini: input $0.15, output $0.60, cached input $0.075 / triệu token, ngày áp dụng 12/12/2026. Đây là đơn giá Standard do operator cấu hình, không phải hóa đơn; model không có giá/usage vẫn giữ null. Đối chiếu [OpenAI Pricing](https://developers.openai.com/api/docs/models/gpt-4o-mini).

Tài khoản `dai@example.com` đã nâng admin và đổi mật khẩu mạnh qua luồng xác thực, thu hồi các phiên cũ. Thông tin đăng nhập mới được lưu riêng tại `tmp/private/dai-admin-access.json`, ACL chỉ cho người dùng Windows hiện tại, bị Git ignore. Không đưa file này lên Git hoặc gửi cho người khác. Cập nhật mật khẩu đã lưu của Cốc Cốc khi đăng nhập lại; có thể tự đổi tiếp tại `/account`.

Sau đổi env/code dùng `python tools/run_local.py restart --build`; URL duy nhất **http://127.0.0.1:3000**. Docker full đã kiểm tra cấu hình; kết quả chạy thật trong vòng này là app local + PostgreSQL Docker dùng chung, không nhận là đã kiểm thử image full Docker vừa build.
