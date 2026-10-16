# EDUMIND AI — BƯỚC 7: PostgreSQL pgvector + Retrieval/RAG Context

## Phạm vi / giới hạn (đọc trước)

- **Đại:** migration, lưu embedding, REST API, kiểm tra quyền, giao diện tìm nguồn.
- **Huy:** `EmbeddingServiceProtocol`, `FixtureEmbeddingService`, `BGEEmbeddingService`, `RetrievalService`, `SourceAwareRAGService`, `SourceChunk`/`RAGContext`.
- Không thay đổi `ai_core`. Không tự tải BGE-M3 hay sử dụng Gemini.
- Kết quả Bước 7 là **các đoạn văn bản, trang và trích dẫn nguồn**; chưa sinh câu trả lời bằng LLM, chưa khẳng định supported claim.
- Mặc định `EMBEDDING_MODE=disabled` nên index/search trả HTTP 503 (rõ ràng, không fallback giả).
- Chế độ `fixture_test` sử dụng lexical token-hashing (không phải semantic AI). Chỉ cho phép `ENVIRONMENT=development/test`, phục vụ chạy demo quy trình và test API.
- Chế độ `real_model` yêu cầu có **BGE-M3 1024d tải sẵn** tại local path, Hub revision commit 40 ký tự đã pin, và `FlagEmbedding`. Mọi vector phải khớp revision/mode/fingerprint; không trộn các cấu hình embedding.
- API index chạy đồng bộ MVP nên tài liệu lớn sẽ mất thời gian; production chuyển worker có checkpoint và giới hạn concurrency.

## 1. Cài bản cập nhật

**Nhớ sao lưu code đang chỉnh**. Giải nén ZIP Bước 7; sao chép các thư mục `backend/`, `database/`, `frontend/` từ gói cập nhật vào `E:\java1\EduMind_AI-main`, hợp nhất **chỉ các file được đóng gói**.

Tuyệt đối **không đụng** `ai_core/`, `backend/.env`, `backend/alembic.ini`, migration 0001 và 0002, `frontend/.env.local`, `node_modules/`, file PDF đã tải, PostgreSQL volume. Nếu bạn đã tự sửa những file trùng tên, so sánh trước khi ghi đè.

Các file mới chính:

```
backend/app/db/models/chunk_embedding.py          # PostgreSQL vector(1024)
backend/app/services/retrieval_pg.py               # PostgreSQL adapter cho AI retrieval
backend/app/services/embedding_provider.py        # Chọn real/fixture/disabled có kiểm soát
backend/app/api/v1/endpoints/retrieval.py          # Index & search với owner ACL
backend/app/schemas/retrieval.py                   # HTTP schemas
backend/tests/test_retrieval.py                    # Test an toàn trên SQLite in-memory
database/migrations/versions/0003_chunk_embeddings.py
frontend/components/document-retrieval.tsx        # Giao diện tìm nguồn
```

Cập nhật thêm: `backend/app/core/config.py`, `backend/app/db/models/__init__.py`, `backend/app/api/v1/router.py`, `backend/pyproject.toml`, `frontend/lib/api.ts`, `frontend/lib/types.ts`, `frontend/components/document-detail.tsx`, `frontend/tests/contracts.test.mjs`.

## 2. Trình tự chạy ở Windows (CMD trong VS Code)

### 2.1. Kiểm tra Docker/PostgreSQL

```
cd /d E:\java1\EduMind_AI-main
docker compose -f infra\docker\compose.db.yml up -d
docker compose -f infra\docker\compose.db.yml ps
```

Container `edumind-postgres` cần trạng thái `healthy`. `DATABASE_URL` ở `backend/.env` phải chứa **mật khẩu PostgreSQL đang dùng của bạn**, không sao chép password mới vào code / Git.

### 2.2. Cài thư viện

```
.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[test]"
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
```

Không cần cài `pgvector` Python package vì adapter hiện tại dùng lệnh SQL có tham số và PostgreSQL extension `vector` đã được Bước 3 tạo.

### 2.3. Chọn một chế độ embedding trong `backend/.env`

**Demo nhanh, có gắn nhãn rõ là giả lập**:

```
APP_VERSION="0.5.0"
ENVIRONMENT="development"
EMBEDDING_MODE="fixture_test"
```

Chế độ này tạo vector token-hash 1024 chiều, tìm kiếm theo tương đồng từ vựng để kiểm tra luồng tích hợp; không báo là BGE hoặc kết quả semantic thực.

**Chạy thật BGE-M3 sau khi đã có weights trong máy:**

```
APP_VERSION="0.5.0"
ENVIRONMENT="development"
EMBEDDING_MODE="real_model"
BGE_MODEL_PATH="E:/models/bge-m3/snapshots/your_40_char_revision"
BGE_MODEL_REVISION="your_40_char_revision"
BGE_DEVICE="cpu"
```

*Đường dẫn và revision phía trên là chỗ điền, không phải dữ liệu hiện có.* Huy phải xác minh model revision/weights và điều kiện RAM/GPU. Muốn cài thêm thư viện inference thật, dùng `pip install FlagEmbedding` vào `.venv` sau khi xác minh yêu cầu tài nguyên và phiên bản. Module AI Core sẽ từ chối tự tải model.

**Không dùng mode giả lập trên website công khai.** Để tắt hoàn toàn embedding: `EMBEDDING_MODE="disabled"`.

### 2.4. Chạy Alembic (giữ nguyên alembic.ini bạn đã sửa ở Bước 3)

```
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
```

Kết quả cần là `0003_chunk_embeddings (head)`. Chỉ thêm bảng `chunk_embeddings`, **không xóa dữ liệu người dùng/PDF/chunks**.

Nếu gặp lại `UnicodeDecodeError cp1252`: file `alembic.ini` đang chứa chú thích ngoài ASCII. **Giữ bản đã sửa chạy được**, không chép lại `alembic.ini` cũ từ ZIP bước trước. Không dùng `downgrade` để xử lý lỗi encoding.

Kiểm tra bảng/vector extension:

```
docker exec edumind-postgres psql -U edumind_user -d edumind_db -c "SELECT extname FROM pg_extension WHERE extname='vector';"
docker exec edumind-postgres psql -U edumind_user -d edumind_db -c "\d chunk_embeddings"
```

### 2.5. Chạy backend

```
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Mở: http://127.0.0.1:8000/docs

### 2.6. Chạy frontend (terminal thứ hai)

```
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd install
npm.cmd run dev
```

Mở http://127.0.0.1:3000. Nếu gặp lỗi `ECONNRESET` từ npm (đã từng gặp ở Bước 6) cần xử lý mạng/cài node_modules trước; không liên quan DB.

## 3. Kiểm tra trên Swagger (có đăng nhập)

1. `POST /api/v1/auth/login` -> nhận Bearer JWT; bấm **Authorize**.
2. Upload một PDF có văn bản ở `POST /api/v1/documents/upload`; đợi job `completed`.
3. Mở `GET /api/v1/documents/{document_id}/chunks` để xác nhận có chunks.
4. Gọi `POST /api/v1/retrieval/documents/{document_id}/index`. Kết quả `indexed`, lặp lại sẽ trả `already_indexed` (không tạo trùng).
5. `POST /api/v1/retrieval/search` (nhớ thay ID thật):

```json
{
  "query": "TCP/IP hoạt động như thế nào?",
  "document_ids": ["DOC_ID_THAT"],
  "top_k": 5,
  "token_budget": 1024
}
```

Kết quả có `context.status`, `context.passages`, `context.evidence_references`, `embedding_mode`, và `generated_answer=null`.

Trên Frontend mở chi tiết PDF: có vùng **Tìm kiếm kiến thức trong PDF**, nút **Lập chỉ mục** và ô **Tìm nguồn**; khi chế độ fixture hoạt động có cảnh báo không phải tìm kiếm BGE-M3.

**HTTP** thường gặp:

- `401`: chưa/không còn JWT.
- `404`: tài liệu không thuộc tài khoản hiện tại hoặc không tồn tại.
- `409`: PDF chưa xử lý xong, không có chunks, hoặc index có dữ liệu dở dang.
- `422`: dữ liệu đầu vào thiếu hoặc sai.
- `503`: mode bị tắt, BGE chưa có weights, PostgreSQL không kết nối hoặc vector query lỗi.

## 4. Giải thích các đoạn code quan trọng

| Đoạn | Ý nghĩa |
|---|---|
| `Vector1024` | Cột `vector(1024)` Postgres cho BGE-M3; SQLite chỉ để test |
| `metadata_key()` | SHA-256 từ model ID/revision/fingerprint/dimension/metric/mode; cấm trộn indexes khác cấu hình |
| `chunk_from_db()` | Đọc đúng `chunk_id`, text, page và `source_spans` do Huy sinh |
| `get_embedding_service()` | Mode `disabled/fixture_test/real_model` được chọn minh bạch |
| `PGVectorStore.add_embeddings()` | Lưu vector và model metadata trong transaction; không ghi đè tùy ý |
| `PGVectorStore.search_similar()` | PostgreSQL `<=>` (cosine distance); các tài liệu và model scope được lọc |
| `_owned_document()` | Kiểm tra chủ sở hữu *trước khi* index PDF |
| `SourceAwareRAGService.retrieve()` | Dùng thuật toán Huy để lọc context và tạo reference có nguồn |
| `DocumentRetrieval` | Chỉ hiển thị đoạn nguồn và similarity, không suy diễn câu trả lời |

## 5. Chạy test an toàn

```
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
```

Trong môi trường chuẩn bị gói: `34 passed` trên SQLite in-memory (trong đó 6 test mới Bước 7), `6/6` Node contract tests, migration `0003` chạy qua SQLite riêng. Chưa kiểm thử dịch vụ pgvector trên PostgreSQL Docker Windows của bạn và chưa chạy BGE model thật. `npm build` cần chạy trên máy có đầy đủ node_modules, chưa xác minh tại đây.

## 6. Những gì chưa được làm

- Chưa có dữ liệu thật / benchmark Recall@k, MRR, grounding accuracy.
- Chưa có LLM question answering hoặc Gemini-generated answer.
- Chưa có hybrid/semantic re-ranking và concept filters (nếu yêu cầu sẽ phải có bảng concept mapping).
- Chưa có HNSW index; trước hết đo thử với 800–1200 chunks và sau đó quyết định.
- Chưa có worker/queue bền vững và batch/resume ingestion embedding cho PDF dài.

Bước 8: tích hợp học liệu AI (summary/flashcard/quiz candidate), Quality Gate và lưu các artifact đã duyệt, dựa vào contracts do Huy cung cấp.
