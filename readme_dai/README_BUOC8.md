# EDUMIND AI — BƯỚC 8: SUMMARY, FLASHCARD, MINDMAP + QUALITY GATE

## 0. Phạm vi và tình trạng tệp

- File ZIP `EduMind_AI-main (1).zip` mới nhất bạn cung cấp **chỉ có** `ai_core/`, `docs/`, `research/`, **không có** `backend/` và `frontend/`.
- Gói `EduMind_AI_Buoc8_Learning_QualityGate.zip` là **PATCH** áp lên dự án Windows đã hoàn thành **Bước 7** do Đại xây dựng. Các file Backend/Frontend nền được đối chiếu với gói Bước 7 đã gửi trong hội thoại và code AI đối chiếu với ZIP mới.
- Không chép đè AI Core của Huy, không chép đè `.env`/`alembic.ini`, không xóa database/migration cũ. Nếu các file local của bạn đã sửa nhiều, dùng chức năng **Compare** của VS Code trước khi Replace.
- Bước 8 chỉ làm **summary, flashcard, mindmap**; MCQ/Quiz sẽ thuộc Bước 9.

## 1. Vai trò hai thành viên

| Huy — ai_core | Đại — backend/frontend/database |
| --- | --- |
| `KnowledgeExtractionService`, các `*Generator` | API `/api/v1/learning/...` |
| `QualityGateService`, provenance, evidence | Quản lý PostgreSQL (`learning_artifacts`) |
| `FixtureLLMProvider`, `GeminiProvider` | Chọn provider, giữ secrets trong `.env` |
| Retrieval/RAG Context | Quyền truy cập document, biểu diễn React Flow |

**Không** lấy một kết quả `fixture_test` làm benchmark AI thật; **không** coi status `accepted` của Quality Gate chưa hiệu chỉnh là đánh giá độc lập của giảng viên/chuyên gia.

## 2. Chép patch (Windows / VS Code)

1. Sao lưu và commit (nếu nhóm thống nhất) code hiện tại. Tối thiểu lưu bản sao `backend/app`, `frontend` trước khi hợp nhất.
2. Giải nén `EduMind_AI_Buoc8_Learning_QualityGate.zip`.
3. Sao chép và **Merge** các thư mục `backend/`, `database/`, `frontend/` vào `E:\java1\EduMind_AI-main`.
4. **KHÔNG ghi đè**: `ai_core/`, `backend/.env`, `backend/alembic.ini`, `frontend/.env.local`.
5. Mở `README_BUOC8.md` (file này) và chạy những lệnh bên dưới.

## 3. Cấu hình

Mở `backend/.env`, **giữ nguyên** `DATABASE_URL` (mật khẩu PostgreSQL đã cập nhật trên máy) và `JWT_SECRET_KEY`, thêm:

```dotenv
APP_VERSION="0.6.0"
EMBEDDING_MODE="fixture_test"
LLM_MODE="fixture_test"
```

- `fixture_test` là provider trích xuất có tính xác định, không phải Gemini và không tạo semantic BGE thật. Chỉ hỗ trợ development/test.
- Khi muốn chạy model thật, trước hết chuẩn bị local BGE-M3 **đúng revision** theo Bước 7, sau đó trong `backend/.env` dùng `EMBEDDING_MODE="real_model"`, `LLM_MODE="real_model"`, `GEMINI_API_KEY="..."`, `LLM_MODEL="gemini-2.5-flash"`. Kiểm tra tài khoản/quyền/giá dịch vụ và xin phép rõ ràng trước khi gọi dịch vụ ngoài.
- Trong giao diện, nếu dùng LLM bên ngoài phải tích ô đồng ý gửi đoạn PDF đã truy xuất. Server cũng tự chặn khi chưa đồng ý.
- Đặt API key **CHỈ** ở Backend `.env`; tuyệt đối không ghi trong Next.js hoặc commit Git.

## 4. Cài thư viện

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[test]"
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
cd frontend
npm.cmd install
```

Frontend dùng `@xyflow/react` để hiển thị Mindmap và tự cài qua `npm install`. Nếu mạng báo ECONNRESET, sửa kết nối npm trước; không cần cài lại Python/PostgreSQL.

## 5. Migration CSDL

Khởi động Docker và kiểm tra PostgreSQL:

```bat
cd /d E:\java1\EduMind_AI-main
docker compose -f infra\docker\compose.db.yml up -d
docker compose -f infra\docker\compose.db.yml ps
cd backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
```

Kết quả mong đợi: `0004_learning_artifacts (head)`. Migration này thêm bảng `learning_artifacts` lưu `candidate_json`, `quality_json`, `validation_status`, version/nguồn trong candidate; không tự xóa bảng cũ. Không chạy `downgrade` trên cơ sở dữ liệu cần giữ. Nếu Alembic báo UnicodeDecodeError hãy giữ file `alembic.ini` phiên bản ASCII đã sửa ở bước trước, patch này không chứa INI.

Kiểm tra bằng psql:

```bat
docker exec -it edumind-postgres psql -U edumind_user -d edumind_db
```

Tại dòng psql: `\dt`, `\d learning_artifacts`, `\q`.

## 6. Chạy ứng dụng

**Terminal 1 (FastAPI)**

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 (Next.js)**

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd run dev
```

- Swagger: `http://127.0.0.1:8000/docs`
- Web: `http://127.0.0.1:3000`

## 7. Kiểm tra thủ công API

1. Đăng nhập trong Swagger bằng tài khoản Bước 4.
2. Có PDF đã xử lý thành công (`status=processed`, có `source_chunks`).
3. Bước 7: gọi `POST /api/v1/retrieval/documents/{document_id}/index` ít nhất một lần cho embedding mode hiện tại. *Không có vector index thì Bước 8 trả HTTP 409, không tự dựng nguồn giả.*
4. Bước 8: `POST /api/v1/learning/documents/{document_id}/generate`:

```json
{
  "artifact_type": "summary",
  "query": "Khái niệm và nội dung trọng tâm của tài liệu",
  "topic": "Mạng máy tính",
  "top_k": 5,
  "token_budget": 1024,
  "allow_external_processing": false
}
```

Thử `artifact_type` = `flashcard`, `mindmap`. Kết quả có `status`, `mode`, `dqs`, `warnings`, `rejection_reasons`, `evidence_ids`; `payload` chỉ xuất hiện khi status `accepted`.

5. Danh sách: `GET /api/v1/learning/documents/{document_id}/artifacts`.
6. Trên trang chi tiết PDF, chọn khu vực **Học liệu từ PDF**, nhập query, chủ đề và loại học liệu → **Tạo học liệu có kiểm định**.
7. Tài khoản khác truy cập PDF không thuộc sở hữu sẽ gặp HTTP 404. Khách chưa đăng nhập gặp 401.

## 8. Các file và cách hoạt động

| File | Chức năng |
| --- | --- |
| `backend/app/services/llm_provider.py` | Chọn fixture/Gemini rõ ràng; ngăn fixture ở production |
| `backend/app/services/learning.py` | Retrieval → Extraction → Generator → Quality Gate → DB |
| `backend/app/api/v1/endpoints/learning.py` | API yêu cầu JWT, chỉ tài liệu thuộc người dùng |
| `backend/app/schemas/learning.py` | Kiểu request/response, giới hạn query và token |
| `backend/app/db/models/learning_artifact.py` | Bảng ghi cả candidate và quyết định Gate |
| `database/migrations/versions/0004_learning_artifacts.py` | Tạo bảng DB bằng Alembic |
| `frontend/components/document-learning.tsx` | Form tạo học liệu, trạng thái xét duyệt, summary/flashcard |
| `frontend/components/learning-mindmap.tsx` | React Flow, không tự nối các node không có evidence |

### Đoạn code quan trọng

```python
# Chỉ lấy document thuộc user (check trước khi AI nhìn nguồn).
document = owned_processed_document(db, user.id, document_id)

# Retrieval dùng PostgreSQL pgvector adapter Bước 7.
context = rag.retrieve(request.query, allowed_document_ids=[document.id], document_ids=[document.id], ...)

# Huy trích KnowledgeUnit và evidence từ CHÍNH context đó.
extracted = KnowledgeExtractionService(llm).extract(chunks, permission_status={document.id: "permitted"}, topic=request.topic)

# Huy quyết định accepted/rejected/needs_review bằng Quality Gate.
report = QualityGateService().evaluate_set([candidate], knowledge_units=valid_units, evidence=evidence, chunks=chunks, ...)

# Đại lưu cả candidate và quyết định Gate cho việc kiểm tra và review.
db.add(LearningArtifact(candidate_json=candidate.model_dump(mode="json"), quality_json=decision.model_dump(mode="json"), ...))
```

Đoạn trên tóm tắt quy trình, dấu `...` **không phải** mã hoàn chỉnh. Hãy dùng file code đã có trong ZIP.

**DQS** dùng trọng số `0.25 grounding + 0.20 completeness + 0.20 consistency + 0.15 coverage + 0.10 uniqueness + 0.10 format_validity`. Thành phần chưa đánh giá → `dqs: null`, không tự coi là 0/1. Ngưỡng trong Quality Gate hiện là giá trị kỹ thuật **chưa hiệu chỉnh bằng bộ gold**.

## 9. Test không làm thay đổi PostgreSQL

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\python.exe -m pytest ai_core\tests -q
cd frontend
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
```

Kết quả kiểm thử trên môi trường tạo patch:
- Backend: **40 passed**, bằng SQLite in-memory (6 test Bước 8 cộng 34 test cũ).
- AI Core của file ZIP vừa cung cấp: **296 passed, 2 skipped** (BGE/Gemini thật cần opt-in).
- Frontend source/API contract: **7 passed**.
- Alembic: SQLite migration từ `0001` tới `0004` thành công.
- **Chưa kiểm chứng** PostgreSQL Docker/pgvector thật hoặc `npm run build` trên Windows của bạn.

## 10. Phạm vi và hạn chế

- Chế độ `fixture_test` phục vụ demo đường truyền và kiểm thử: văn bản trích xuất chủ yếu là extractive, không phải AI thật.
- Không gọi Gemini khi `LLM_MODE=disabled` hoặc `fixture_test`; không gửi PDF ra ngoài khi thiếu opt-in ở request.
- Tạo học liệu là lời gọi HTTP đồng bộ: PDF nhiều trang/LLM chậm cần worker/queue, retry, quota, rate limit ở giai đoạn production.
- `accepted` là vượt **Quality Gate kỹ thuật** với ngưỡng chưa hiệu chỉnh, **không phải** được con người kiểm duyệt; `needs_review`/`rejected` lưu lại để audit nhưng không hiển thị nội dung như học liệu đã qua Gate.
- Mindmap fixture có thể chỉ gồm node rời rạc. Không tự vẽ cạnh thiếu evidence.
- Nếu Backend máy bạn có chỉnh sửa khác gói Bước 7, hãy Compare/Merge thay vì chép đè mù quáng.
- Chức năng kiểm tra MCQ/Quiz Session, lịch sử trả lời và BKT sẽ tiếp tục ở Bước 9.
