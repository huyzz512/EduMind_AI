# Cập nhật độ tin cậy worker — 02/11/2026

## Thay đổi

- Generation được flush trong transaction của worker. `finish()` commit đồng thời run và trạng thái job. Nếu commit thất bại, cả hai được rollback. Run do phiên bản cũ lưu dở được kiểm định và phục hồi trước khi gọi provider.
- Lease hết hạn, bị thay token hoặc yêu cầu hủy đều ngăn lưu kết quả. Preparation giữ PostgreSQL advisory lock theo cache identity trên một connection riêng, xuyên suốt các commit của repository. Job gặp identity đang xử lý được hoãn mà không mất lượt gọi provider. Connection/process chết sẽ giải phóng khóa; mất kết nối đúng lúc gọi AI vẫn có thể gây gọi lại ở lần phục hồi.
- PDF có worker độc lập, lease, heartbeat và retry hữu hạn cho lỗi tạm thời. Pages/chunks và trạng thái hoàn tất được commit cùng transaction. Job `running` cũ chưa có lease được worker nhận lại.
- Upload cùng owner được tuần tự hóa bằng khóa row user trước khi kiểm tra hash, tương thích database đã có bản sao lịch sử. Không xóa/gộp tài liệu cũ. Các writer ngoài API cũng phải tuân thủ cơ chế này.
- Giới hạn mặc định: 8 job v2 đang chờ/chạy và 100 job có xử lý AI ngoài trong 24 giờ trên mỗi user. Idempotent replay vẫn được trả về khi đã chạm giới hạn. Đây là giới hạn số job, không phải giới hạn chi phí tiền tệ; retry của một job vẫn có giới hạn riêng.
- `LEARNING_LLM_MODEL` áp dụng cho v2 generation, `REVIEW_LLM_MODEL` áp dụng cho critic/revision, còn extraction dùng `LLM_MODEL`. Thay model học tập không tự làm mất preparation cache.
- Metadata MCQ được ghi theo lượt gọi thực, gồm các lượt tạo/kiểm định bị loại trong batch hoàn tất; không nhân bản draft call theo số câu được chấp nhận. Lượt upstream lỗi chưa trả usage vẫn không có số token để thống kê.
- API preparations gom các truy vấn đếm theo state; UI phân biệt feature flag và heartbeat worker thật, hiển thị các mốc xử lý thay vì trạng thái cố định.

## Migration và Docker

Migration mới: `0010_worker_reliability`, bổ sung cột lease/retry cho `processing_jobs` và bảng `worker_heartbeats`. Không sửa migration cũ hoặc xóa dữ liệu trong upgrade.

Dừng các worker/API bản cũ trước khi chuyển sang schema mới để tránh chúng tiếp tục xử lý mà chưa kiểm tra lease. Sau khi đã có backup theo quy trình của môi trường triển khai, chạy từ thư mục gốc:

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 stop backend v2-worker pdf-worker
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 build migrate frontend
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 run --rm migrate
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 up -d
```

Chỉ dùng profile `v2` khi đã chủ động bật các flag tương ứng trong `.env.docker`. Không tự bật generation/preparation hoặc gọi OpenAI khi chưa cấu hình ngân sách. Nếu chưa dùng v2, bỏ `--profile v2`; `pdf-worker` vẫn chạy để xử lý upload.

`backend.Dockerfile` là nguồn build chính, cài Redis client từ `backend/pyproject.toml`. `backend.redisfix.Dockerfile` chỉ còn là wrapper kiểm tra image gốc; không cài thêm bộ dependency khác. Wrapper phải được build với tên image đầu ra khác image gốc.

`pdf-worker` luôn chạy; `v2-worker` thuộc profile v2. Mỗi worker có probe `python -m app.workers.health pdf|v2`, được cập nhật sau heartbeat DB thành công. Migration job tắt healthcheck HTTP; API giữ healthcheck HTTP riêng. Redis không chặn worker khởi động: worker chuyển sang polling PostgreSQL nếu Redis chưa sẵn sàng.

## Chạy local

Từ `backend/`, sau khi migration đã hoàn tất:

```powershell
python -m app.workers.pdf
python -m app.workers.v2
```

Hai lệnh là hai tiến trình riêng. Đặt `PDF_BACKGROUND_TASKS_ENABLED=false` để chỉ worker PDF xử lý upload. Giá trị `true` giữ fast-start local sau upload; worker vẫn cần chạy để phục hồi job khi API khởi động lại. Docker đã đặt giá trị này thành `false`.

Các tham số mới đã có trong env example: `PDF_POLL_SECONDS`, `PDF_LEASE_SECONDS`, `AI_V2_MAX_ACTIVE_JOBS`, `AI_V2_DAILY_PAID_JOB_LIMIT`. Không thay secret hay tự bật các flag ở file `.env` thật.

## Kiểm thử

```powershell
python -m pytest backend/tests tools/test_step12.py -q
python -m pytest ai_core/tests -q
node --test frontend/tests/*.test.mjs
npm.cmd run lint:types --prefix frontend
```

Đặt `PYTHONPATH` tới `backend` và `ai_core` nếu chưa cài package editable. Mặc định không chạy các test gọi AI thật.

Concurrency và migration PostgreSQL có bộ test opt-in:

```powershell
$env:EDUMIND_TEST_POSTGRES_BIN = 'C:/Program Files/PostgreSQL/18/bin'
python -m pytest backend/tests/test_worker_postgres.py -q
```

Bộ test này tự tạo cluster PostgreSQL tạm trên cổng localhost trống, dừng cluster khi kết thúc; không dùng `DATABASE_URL` và không kết nối service PostgreSQL có sẵn. Kiểm tra: tranh chấp claim job, preparation chỉ gọi provider mock một lần, quota với nhiều request, upload đồng thời, phục hồi PDF và migration giữ dữ liệu cũ.
