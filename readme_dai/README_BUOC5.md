# EduMind AI — Bước 5: Tải PDF, Processing Job và tích hợp `ai_core`

> Dành cho Phạm Quốc Đại — phần Backend/Storage/Product Integration. Code được xây trên bản **Bước 3 + Bước 4** đã phát hành trước đó. Không viết lại thuật toán AI của Huy.
>
> **Bản vá chỉ chứa file mới/được sửa**, không có `backend/.env`, `backend/alembic.ini`, `ai_core/` hay migration mới. **KHÔNG** chép đè toàn bộ dự án hay xóa PostgreSQL/volume.

## 0. Chuẩn bị

- Mở VS Code tại `E:\java1\EduMind_AI-main`.
- Backend Bước 4 đã chạy, tài khoản đăng nhập được và Alembic đang ở `0002_user_role (head)`.
- Docker Desktop & PostgreSQL đang hoạt động (`docker compose -f infra\docker\compose.db.yml ps`).
- `backend/.env` hiện có `DATABASE_URL` dùng mật khẩu PostgreSQL đang hoạt động và `JWT_SECRET_KEY` riêng. **Không đưa các giá trị này lên Git.**

## 1. Ghép bản vá

1. Giải nén ZIP Bước 5.
2. Chép thư mục `backend/` (và README) vào thư mục dự án, cho phép gộp thư mục và cập nhật file `config.py`, `documents.py`, `pyproject.toml`, `test_health.py`.
3. Giữ nguyên `ai_core/`, `backend/.env`, `backend/alembic.ini`, `database/migrations/`, `infra/`.
4. Tham khảo `backend/.env.example`; **không ghi đè** file `.env` đang chứa cấu hình riêng của máy.
5. Không cần tạo/chạy migration mới. Bước 3 đã có `documents`, `document_pages`, `source_chunks`, `processing_jobs`.

## 2. Cài đặt trên CMD — Windows + VS Code

Ở thư mục gốc:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[test]"
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
.\.venv\Scripts\python.exe -c "import pymupdf, edumind_ai_core, fastapi; print('AI Core + FastAPI OK')"
```

Giữ nguyên cấu hình DB/JWT hiện tại trong `backend/.env`. Thêm hai dòng (tùy chọn):

```dotenv
APP_VERSION="0.4.0"
MAX_UPLOAD_BYTES=15728640
```

- `UPLOAD_DIR` có thể bỏ qua: mặc định là **`backend/uploads/`**, riêng tư, chưa được expose trên FastAPI.
- Giới hạn upload mặc định: **15 MiB**; code đọc file từng khối 1 MiB để hạn chế chiếm RAM.
- Không sử dụng mật khẩu PostgreSQL làm `JWT_SECRET_KEY`.

## 3. Khởi động

1. Khởi động PostgreSQL, kiểm tra container `healthy`:

```bat
docker compose -f infra\docker\compose.db.yml ps
```

2. Nếu trước đó chưa cập nhật migration Bước 4:

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
```

Mong đợi: `0002_user_role (head)`. Nếu đang ở `0001_initial`, sử dụng `upgrade head`; **đừng tạo thêm migration mới**.

3. Chạy API:

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Truy cập `http://127.0.0.1:8000/docs`.

## 4. Các API — đều cần Bearer JWT

| HTTP | Path | Ý nghĩa |
|---|---|---|
| POST | `/api/v1/documents/upload` | Nhận một PDF (form-data tên field `file`), trả **202** + `document_id`, `job_id` |
| GET | `/api/v1/documents` | Danh sách tài liệu của tài khoản đang đăng nhập |
| GET | `/api/v1/documents/{document_id}` | Metadata + trạng thái PDF |
| GET | `/api/v1/documents/{document_id}/jobs/{job_id}` | Trạng thái job, `stage`, `error_code` |
| GET | `/api/v1/documents/{document_id}/pages` | `raw_text`, `cleaned_text` từng trang |
| GET | `/api/v1/documents/{document_id}/chunks` | Chunks + ID nguồn, trang và spans |

### Thử trực tiếp trên Swagger

1. `POST /api/v1/auth/register`: tạo tài khoản nếu chưa có.
2. Bấm **Authorize** trên Swagger, nhập email ở ô username và password (FastAPI tự lấy JWT).
3. Chạy `POST /api/v1/documents/upload` và chọn PDF có text (ví dụ tài liệu bài giảng xuất PDF từ Word). Chọn **Execute**.
4. Phản hồi dự kiến (các ID là ví dụ, không phải ID thực tế):

```json
{
  "document_id": "f8a40a75a0344f2ab87333785c899a7e",
  "job_id": "86f4667e48a946c0aa28368284e96bc4",
  "status": "queued",
  "duplicate": false
}
```

5. Thay `document_id`, `job_id` ở `GET /documents/{document_id}/jobs/{job_id}` rồi Execute. Vì đây là bản MVP BackgroundTasks, sau khi response upload hoàn tất, job thường đã xử lý xong với PDF nhỏ, nhưng **không được giả định** mọi job đều hoàn tất ngay.
6. Nếu `status=completed`, xem `/pages` và `/chunks`. Mỗi chunk lưu `source_block_ids`, `source_spans` để truy xuất lại nguồn PDF.
7. Nếu `status=needs_ocr`, PDF/trang đang không có text layer; hệ thống không tự bịa text hoặc tự gọi OCR. Nếu `status=failed`, xem `error_code` mà không lộ nội dung PDF.

**Các trạng thái:** `queued` -> `running` -> `completed`, `needs_ocr` hoặc `failed`. Khi `needs_ocr`, chunks có thể chỉ gồm các trang có text; PDF chưa hoàn tất xử lý OCR.

**Trùng PDF:** Cùng user và cùng SHA-256 sẽ trả tài liệu/job đã có (`duplicate: true`). Các lượt upload **đồng thời** chưa có unique constraint đảm bảo chống trùng tuyệt đối; bổ sung ở sprint sau khi chốt migration, không sửa DB tùy ý.

## 5. Chỗ code cần học kỹ

- **`app/api/v1/endpoints/documents.py`**:
  - `upload_pdf`: xác minh JWT, kiểm tra tên file, đọc từng 1 MiB, giới hạn dung lượng, nhận dạng dấu `%PDF-`, tính SHA-256 và ghi tệp tạm.
  - `staging.replace(target)`: chỉ đưa file vào nơi lưu cuối cùng sau khi đã đọc đủ (tránh worker đọc file chưa hoàn chỉnh).
  - `db.add_all([document, job]); db.commit()`: lưu một tài liệu và processing job trong một transaction.
  - `background_tasks.add_task(...)`: gửi lệnh xử lý **sau khi trả response HTTP**.
  - `_owned_document`: chặn việc xem tài liệu của người khác bằng `owner_id` tại truy vấn SQL.
- **`app/services/storage.py`**:
  - `document_path`: vị trí lưu tính từ `settings.upload_dir`, `owner_id`, `document_id` do server tạo; KHÔNG bao giờ ghép trực tiếp tên file người dùng vào đường dẫn.
  - `storage_reference`: truyền tham chiếu opaque cho AI Core; không làm URL tải file công khai.
- **`app/services/pdf_processing.py`**:
  - `DocumentReference`: yêu cầu hợp đồng của Huy có `document_id`, `source_ref`, `sha256`, `dataset_version`.
  - `PDFPipeline.run(path, reference=...)`: gọi parser PyMuPDF → cleaning → chunking trong AI Core.
  - `DocumentPage`: raw và cleaned giữ riêng; trang bắt đầu từ 1.
  - `SourceChunk`: `id` lấy từ `chunk.chunk_id`; giữ trang/blocks/spans/version, không tạo ID hoặc offset khác.
  - `db.commit()`: các trang, chunks và trạng thái xử lý lưu cùng transaction. Nếu có lỗi, trạng thái chuyển `failed` và không xuất bản học liệu giả.
- **`app/core/config.py`**:
  - `max_upload_bytes`: giới hạn kích thước; 
  - `upload_dir`: thư mục riêng tư; chỉnh qua `.env` theo môi trường.

## 6. Kiểm thử không ảnh hưởng PostgreSQL thật

Ở thư mục gốc dự án:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

**Kết quả trên bản dựng này:** `28 passed` (20 test Bước 4 và trước đó + 8 test Bước 5). Tám test mới gồm: PDF hợp lệ và provenance, upload trùng, quyền truy cập, file quá lớn, file không hợp lệ, PDF hỏng, trang cần OCR và tên file kiểu Windows. Các test dùng **SQLite in-memory** và thư mục tạm riêng, **không kết nối PostgreSQL của bạn**. Test PyMuPDF chạy **PDF mẫu tự sinh**, không gọi Gemini/embedding.

## 7. Ranh giới nghiệm thu và hạn chế

- Có **tích hợp parsing + cleaning + chunking thật** từ `ai_core`. Không có OCR, embedding BGE, RAG, flashcards hay Gemini trong bước này.
- Job nền hiện là `BackgroundTasks` chạy **trong process**. Nếu Uvicorn restart/crash, job queued/running có thể bị bỏ dở; chưa có worker riêng hoặc cơ chế retry/recovery. Chỉ dùng làm bản MVP local. Ở môi trường nhiều request, cần queue/worker bền vững với locking/idempotency.
- File PDF lưu **trên ổ đĩa Backend**, không lưu trong DB. Production phải thêm kiểm soát kích thước ở reverse proxy, giới hạn đồng thời, chống malware, hạn ngạch theo tài khoản, backup và storage có tính bền vững.
- Các dữ liệu SQLAlchemy và Alembic chưa được kiểm thử trên chính PostgreSQL Docker của bạn: cần kiểm tra thực địa các API, status, pages/chunks bằng Swagger.
- `dataset_version='pilot-v1'` là giá trị cấu hình tạm cho bản thử nghiệm; nhóm phải cùng Huy thống nhất trước khi đánh chỉ số dữ liệu thật.
- Không thay `DATABASE_URL`, không cung cấp khóa/mật khẩu/token trong báo cáo, không tải file PDF có bản quyền/nhạy cảm lên Git.

## 8. Nếu bị lỗi

| Thông báo | Cách xử lý |
|---|---|
| `No module named edumind_ai_core` | Cài `.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[test]"` tại thư mục gốc |
| `No module named pymupdf` | Cài lại package AI Core; kiểm tra Python đang sử dụng là `.venv` |
| `401 Unauthorized` | Đăng nhập/Authorize, token đúng và chưa hết hạn |
| `413 PDF exceeds upload size limit` | PDF lớn hơn `MAX_UPLOAD_BYTES` |
| `415 File is not a PDF` | Tệp không có header PDF; kiểm tra file nguồn |
| `failed`, `error_code=invalid_pdf` | PDF bị lỗi hoặc không đọc được |
| `needs_ocr` | PDF scan/ảnh không có lớp văn bản; cần OCR ở sprint sau |
| `503` hoặc database refused | Kiểm tra Docker PostgreSQL, `DATABASE_URL` trong `.env` |

### Checklist hoàn thành

- [ ] Copy đúng file Bước 5 (không ghi đè `.env`/`ai_core`)
- [ ] Cài Backend + AI Core trong `.venv`
- [ ] Swagger `/docs` hoạt động, `alembic current` là `0002_user_role`
- [ ] Đăng nhập/Authorize bằng JWT
- [ ] Upload được PDF có text, HTTP 202 có `document_id`, `job_id`
- [ ] GET job `completed`, GET pages có `raw_text`, GET chunks có nguồn
- [ ] Upload lại cùng file trả `duplicate: true`
- [ ] Chọn PDF scan hoặc rỗng báo `needs_ocr`, không tạo nội dung giả
- [ ] Chạy `pytest backend\tests -q` và đạt test trên máy bạn

**Bước 6 đề xuất:** Khởi tạo Frontend Next.js để làm trang đăng nhập, trang thư viện tài liệu, nút upload và hiển thị danh sách PDF/trạng thái xử lý qua API FastAPI. Không cần viết lại parser AI.
