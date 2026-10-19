# BƯỚC 9 — QUIZ ENGINE, BKT VÀ GỢI Ý ÔN TẬP (PHẦN PHẠM QUỐC ĐẠI)

## 0. Phạm vi và điều kiện

- Dựa trên Backend Bước 2–8, Frontend Bước 6–8 và `ai_core` từ `EduMind_AI-main (1).zip`.
- Gói này là **PATCH**, không phải source đầy đủ của cả hệ thống. Không thay `ai_core/`, không ghi đè `backend/.env`, `backend/alembic.ini`, `frontend/.env.local` hoặc bất cứ database nào.
- **Đại:** API quản lý Quiz Session, chấm điểm, lưu lịch sử, transaction/idempotency, phân quyền, Frontend. **Huy:** `MCQGenerator`, `QualityGateService`, `BKTService`, `RecommendationService`.
- Chỉ lấy LearningArtifact kiểu `mcq` và trạng thái `accepted`. `needs_review`/`rejected` không được tham gia quiz. Không tự chế câu hỏi nếu chưa có nội dung AI được duyệt kỹ thuật.
- `BKTParameters` mặc định `p_l0=0.4`, `p_t=0.1`, `p_s=0.1`, `p_g=0.25` là **giả định**, chưa được fitted. Gợi ý 60/30/10 là mục tiêu, pool ít câu có fallback.
- `fixture_test` là dữ liệu kiểm thử, không phải Gemini/BGE-M3 thật hoặc chỉ số chất lượng học tập.

## 1. Cấu trúc file gói cập nhật

```text
backend/
  app/
    api/v1/router.py                         # Nối Quiz router
    api/v1/endpoints/quiz.py                  # API Quiz/JWT
    core/config.py                            # version 0.7.0
    db/models/__init__.py                     # Import model mới vào Base.metadata
    db/models/quiz.py                         # 4 bảng Quiz/BKT
    schemas/quiz.py                           # Contract request/response
    schemas/learning.py                       # Cho phép tạo mcq
    services/learning.py                      # MCQGenerator + giấu key khi trả API
    services/quiz.py                          # Xử lý quiz, chấm, BKT, transaction
  tests/
    test_quiz.py
    test_quiz_generate_integration.py
  .env.step9.example

database/migrations/versions/0005_quiz_bkt.py
frontend/
  lib/types.ts
  lib/api.ts
  components/document-quiz.tsx
  components/document-detail.tsx
  tests/contracts.test.mjs
README_BUOC9.md
```

## 2. Chép file vào dự án Windows

1. Sao lưu/commit những code tự sửa của Bước 8.
2. Giải nén ZIP Bước 9 rồi chép **`backend/`, `database/`, `frontend/`** vào `E:\java1\EduMind_AI-main`, cho phép hợp nhất thư mục và cập nhật những file nêu trên.
3. Không xóa/chỉnh `.env`, không dùng `git reset --hard`, không xóa volume Docker.
4. Yêu cầu bộ mã hiện tại đã có các migration `0001`–`0004` và thư viện `ai_core` mới với `BKTService`/`MCQGenerator`.

## 3. Cài thư viện và kiểm tra PostgreSQL

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pip install -e ".\ai_core[test]"
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
docker compose -f infra\docker\compose.db.yml up -d
docker compose -f infra\docker\compose.db.yml ps
```

Mật khẩu CSDL chỉ để trong `backend/.env`, không điền vào file Python, Next.js hoặc README. Đối chiếu `DATABASE_URL` với PostgreSQL trên máy bạn. Nếu đã sửa `alembic.ini` để loại lỗi cp1252/UTF-8 thì **giữ nguyên file đó**.

Bước 9 có thể dùng cấu hình thử nghiệm (bổ sung vào `.env` nếu còn thiếu):

```ini
APP_VERSION="0.7.0"
ENVIRONMENT="development"
EMBEDDING_MODE="fixture_test"
LLM_MODE="fixture_test"
```

Không cần Gemini API key để chạy fixture. Với model thật phải xin phép trước khi gửi văn bản PDF ra dịch vụ ngoài.

## 4. Alembic: tạo 4 bảng mới

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
..\.venv\Scripts\python.exe -m alembic -c alembic.ini current
```

Kết quả kỳ vọng: `0005_quiz_bkt (head)`.

| Bảng | Vai trò | Điểm quan trọng |
|---|---|---|
| `quiz_sessions` | một lượt làm bài của user/tài liệu | status, correct_count, submission_fingerprint |
| `quiz_items` | snapshot câu hỏi từng lượt | answer key chỉ lưu trên server trong `question_json` |
| `quiz_answers` | lựa chọn và BKT result của từng câu | Unique `(session_id,item_id)` chống ghi lặp |
| `learner_mastery` | trạng thái nắm vững theo `(learner_id,concept_id)` | probability 0–1, parameter_version |

Đây là migration **bổ sung**, không xóa dữ liệu cũ. KHÔNG chạy downgrade nếu không muốn mất Quiz/Mastery. Kiểm tra PostgreSQL thật bằng `docker exec -it edumind-postgres psql -U edumind_user -d edumind_db` rồi `\dt`.

## 5. Cách chạy

**Terminal 1:**

```bat
cd /d E:\java1\EduMind_AI-main\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2:**

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd install
npm.cmd run dev
```

Swagger: <http://127.0.0.1:8000/docs>. Web: <http://127.0.0.1:3000>. Tại trang chi tiết PDF có thêm khối **Bài tập trắc nghiệm và BKT**.

## 6. Kiểm tra API trên Swagger đúng thứ tự

**6.1. Tạo MCQ đã qua Quality Gate**

Đăng nhập ở `POST /api/v1/auth/login`, rồi bấm `Authorize` ở đầu Swagger.

1. Chuẩn bị PDF đã hoàn tất Bước 5; lập chỉ mục vector thành công Bước 7.
2. `POST /api/v1/learning/documents/{document_id}/generate` với ID PDF thực tế và JSON:

```json
{
  "artifact_type": "mcq",
  "query": "Tạo một câu hỏi ôn tập dựa trên nguồn trong tài liệu",
  "topic": "Mạng máy tính",
  "top_k": 5,
  "token_budget": 1024,
  "allow_external_processing": false
}
```

3. Kiểm tra `status` trong phản hồi. Chỉ `accepted` là hợp lệ cho Quiz. **API học liệu không trả `payload` đối với MCQ**, để tránh lộ đáp án. Có thể gọi API với chủ đề/câu truy vấn khác, nhưng AI fixture có thể tạo lại cùng ID và backend chống trùng.

**6.2. Tạo phiên Quiz**

`POST /api/v1/quiz/documents/{document_id}/sessions`

```json
{"requested_count": 5, "seed": 42}
```

Phản hồi `201 Created` gồm `id` (session ID), `questions[]` chứa `item_id`, `question_text`, `options`, **không có** `correct_option_id` và `explanation`. Nếu pool chỉ có một MCQ đạt Gate thì chỉ được 1 câu, có `selection_status=insufficient_pool`.

**6.3. Nộp bài**

`POST /api/v1/quiz/sessions/{session_id}/submit`:

```json
{
  "answers": [
    {"item_id": "THAY_ITEM_ID_THAT_1", "selected_option_id": "A"},
    {"item_id": "THAY_ITEM_ID_THAT_2", "selected_option_id": "B"}
  ]
}
```

Phải thay cả `session_id`, `item_id`, `option_id` bằng thông tin **thực nhận** từ API tạo phiên. Phải trả lời đúng một đáp án cho mỗi câu. Backend chấm và trả `correct_count`, `score_percent`, `correct_option_id`, `explanation`, `mastery_next`, `mastery_category`.

Chấm điểm lưu `QuizAnswer` và `LearnerMastery` trong cùng một transaction. Retry với **cùng** các lựa chọn không chấm lại; nộp khác sau khi hoàn thành → 409.

**6.4. Các API còn lại**

| Phương thức | API | Mục đích |
|---|---|---|
| GET | `/api/v1/quiz/sessions/{session_id}` | Xem đề không lộ đáp án |
| GET | `/api/v1/quiz/sessions/{session_id}/result` | Xem đáp án **sau** nộp bài |
| GET | `/api/v1/quiz/me/history` | Danh sách phiên làm bài của người đăng nhập |
| GET | `/api/v1/quiz/me/mastery` | Xem BKT theo concept |
| POST | `/api/v1/quiz/documents/{document_id}/recommendations` | Gợi ý 60/30/10, truyền JSON `{"requested_count":5,"seed":42}` |

Tất cả API yêu cầu JWT. Tài liệu hoặc phiên của user khác → 404.

## 7. Thuật toán và công việc của Đại

- **Chấm điểm:** `is_correct = selected_option_id == correct_option_id`; số đúng/total và phần trăm tính ở Backend. Frontend không biết đáp án đúng trước khi submit.
- **BKT:** gọi `BKTService().update(BKTObservation(...), prior_mastery=...)` của Huy. Chỉ cập nhật `primary_concept_id` (concept đầu tiên được chấp thuận của MCQ), không tự cập nhật đồng thời mọi concept.
- **Transaction/idempotency:** phiên Quiz được khóa `FOR UPDATE` trong PostgreSQL; từng `(learner_id, concept_id)` được khóa advisory transaction để tránh cập nhật Mastery chồng nhau giữa hai phiên; `quiz_answers` có unique constraint; retry cùng nội dung trả kết quả cũ.
- **Recommendation:** gọi `RecommendationService().recommend(...)`, phân phối mong muốn 60% yếu / 30% trung bình / 10% mạnh, Hamilton rounding; báo cả số chọn thực tế và fallback. Không đưa rejected/needs_review vào pool.
- **Lịch sử:** các bản ghi Quiz, lựa chọn, kết quả BKT được lưu lâu dài trong CSDL.

**Giới hạn:** Mới có mức độ mastery theo concept và điểm số; chưa fit các tham số BKT từ dữ liệu học thực tế; chưa có rubric đánh giá chất lượng giáo dục; chưa đo concurrency thật trên PostgreSQL production.

## 8. Kiểm thử không ảnh hưởng PostgreSQL thật

Từ thư mục gốc:

```bat
cd /d E:\java1\EduMind_AI-main
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

**49 tests passed** trong môi trường tạo gói, dùng SQLite in-memory. Các test gồm kiểm tra quyền truy cập, câu hỏi Quality Gate, không lộ answer key, điểm số, BKT, idempotency, input sai, tạo MCQ fixture.

Frontend:

```bat
cd frontend
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
```

Trong môi trường tạo gói chạy được **8/8 contract tests** và kiểm tra cú pháp 20 file TS/TSX. **Chưa chạy build Next.js thực**; bạn cần chạy các lệnh typecheck/build ở Windows sau `npm.cmd install`.

Migration SQLite `0001 → 0005` đã chạy thử. PostgreSQL/pgvector trên máy bạn cần xác minh bằng lệnh Alembic và kiểm tra `/api/v1/health/db`.

## 9. Lưu ý bảo mật

- Không gửi `JWT_SECRET_KEY`, `DATABASE_URL` chứa mật khẩu, access token hoặc `.env` lên GitHub.
- Không gọi `Base.metadata.create_all` trực tiếp với database thật để thay cho Alembic.
- Không tạo đáp án MCQ hoặc gán `accepted` ở Frontend; chỉ Quality Gate được quyết định.
- Chưa nên công bố hệ thống trên internet nếu chưa bổ sung rate limiting, giới hạn phiên, audit logging, kiểm tra tải và quản lý bí mật deployment.
