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

Local có thể dùng `infra/docker/compose.db.yml` để mở PostgreSQL ở `127.0.0.1:5433`; file này dành cho phát triển, có thông tin đăng nhập demo trong cấu hình. Stack full ở mục 4 dùng mạng/volume riêng, không tự trỏ cùng DB đó.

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

Đổi cờ môi trường, image hoặc cấu hình cần cập nhật đúng cả API/worker. Weights ở `models/` được mount read-only; PDF dùng volume riêng. Full stack không expose cổng DB ra host.

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml ps
docker compose --env-file .env.docker -f infra/docker/compose.full.yml logs --since=10m backend pdf-worker
docker compose --env-file .env.docker -f infra/docker/compose.full.yml stop
```

`stop` giữ dữ liệu. Không dùng `down -v` như một bước sửa lỗi mặc định; không sửa/xóa version Alembic hoặc volume để bỏ qua migration.

## 5. Phiên local đã thử API thật (12/12/2026)

Mã nguồn hiện ở `E:\project\EduMind_AI-main`. Web **http://127.0.0.1:3001**, API **8001** (`0.9.0`). Docker demo cũ ở 3000/8000 và database `edumind_db` giữ nguyên, **chưa rebuild sang mã nguồn này**. `backend/.env` dùng database riêng `edumind_integration_local`, migration `0015_community_library`. Key/JWT/storage không được in log hoặc đưa vào Git.

API thật đã được thử qua upload PDF tự biên soạn, preparation, retrieval, hỏi đáp, học liệu, Quiz/BKT, góp ý và cộng đồng. Kết quả/giới hạn chính xác ở [06](06_KIEM_THU_VA_XU_LY_SU_CO.md) và [báo cáo JSON](../output/reports/EduMind_Live_API_Test_2026-12-12.json). PDF 2 trang ở [output/pdf](../output/pdf/EduMind_AI_Tai_lieu_test_CSDL.pdf). Không dùng kết quả này thay cho benchmark/gold/release approval.

Cấu hình **local đang chạy** (mẫu checkout khác vẫn cần tự điền key, DATABASE_URL và JWT_SECRET_KEY):

```dotenv
LLM_MODE="real_model"
LLM_MODEL="gpt-4o-mini-2024-07-18"
LEARNING_LLM_MODEL="gpt-4o-mini-2024-07-18"
REVIEW_LLM_MODEL="gpt-4o-mini-2024-07-18"
LLM_FAST_MODEL="gpt-4o-mini-2024-07-18"
QUALITY_SEMANTIC_REVIEW_ENABLED=true
AI_PIPELINE_V2_ENABLED=true
AI_V2_QUEUE_ENABLED=true
AI_V2_PREPARATION_ENABLED=true
AI_V2_GENERATION_ENABLED=true
AI_V2_QA_ENABLED=true
AI_V2_REDIS_URL=""
EMBEDDING_MODE="real_model"
BGE_MODEL_PATH="E:/project/EduMind_AI-main/models/bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181"
BGE_MODEL_REVISION="5617a9f61b028005a4858fdac845db406aefb181"
BGE_DEVICE="cpu"
QA_RERANKER_MODEL_PATH="E:/project/EduMind_AI-main/models/qa-reranker/snapshots/1427fd652930e4ba29e8149678df786c240d8825"
QA_RERANKER_REVISION="1427fd652930e4ba29e8149678df786c240d8825"
QA_RERANKER_DEVICE="cpu"
QA_CPU_THREADS=2
```

Model được ghim theo **snapshot API thực trả về**. Alias `gpt-4o-mini` trả metadata snapshot khác chuỗi, có thể gây `Extraction lineage mismatch` khi preparation Core so sánh tuyệt đối. Không sửa guard hoặc ghi giả metadata để bỏ qua. `.env.docker` đã đồng bộ bốn model settings; Docker muốn dùng code/config mới phải build/recreate theo mục 4, đối chiếu mount weights ở đường dẫn repo mới và flag riêng của môi trường đó.

Đã cài extra `ai_core[embedding]`; weights BGE/reranker có sẵn tại máy, không tải thêm weights, reranker được đối chiếu manifest/hash. CORS có localhost/127.0.0.1 cả 3000/3001. Redis local để trống, PostgreSQL polling/lease/heartbeat vẫn hoạt động. Embedding thật cần CPU/RAM cho từng process tải model; cấu hình này dùng CPU hai luồng. Không chuyển sang fixture để giả kết quả thật.

Sau khi sửa `.env`, khởi động lại **API và V2 worker**. Worker thử nghiệm cũ ép key rỗng đã được thay bằng worker đọc key hiện hành. Xác minh PID/command line trước khi dừng tiến trình; `tmp/current-local/{backend,v2,pdf,frontend}.json` và `*.log` là artifact cục bộ bị ignore, không dùng PID cũ ở phiên khác. Hướng dẫn khởi chạy chuẩn ở mục 3; API phiên này thêm `--port 8001`.

Từ `backend/`, kiểm tra cấu hình không gọi thêm provider:

```powershell
..\.venv\Scripts\python.exe -m scripts.check_openai_ready
```

CLI hiện **exit 0 / ready=true**, database hiện hành, key có mặt, PDF/V2 worker online. Phạm vi CLI là cấu hình preparation/generation không phải QA; QA được kiểm riêng bằng heartbeat/reranker và hai job thật. Readiness không đảm bảo mọi nội dung được Quality Gate chấp nhận.

Frontend build dùng `NEXT_PUBLIC_API_BASE_URL=/api/v1`, `BACKEND_INTERNAL_URL=http://127.0.0.1:8001`; chạy `npm.cmd run start -- --port 3001`. Khi chuyển thư mục repo, cài lại editable packages theo đường dẫn mới. Giữ secrets ngoài frontend/Git.

Theo [lịch deprecation OpenAI](https://developers.openai.com/api/docs/deprecations), GPT-4o mini và GPT-4.1 mini có lịch ngừng ngày **14/01/2027**. Chọn model kế nhiệm được tài khoản hỗ trợ, kiểm tra Structured Outputs và chốt requested/resolved lineage trước khi đổi model. Không tự suy diễn tên model mới.
