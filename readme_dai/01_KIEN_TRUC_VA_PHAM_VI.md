# 01 · Kiến trúc và phạm vi trách nhiệm

[Mục lục](README.md) · [Vận hành](02_CAI_DAT_VA_VAN_HANH.md)

## 1. Phân công

| Thành viên | Phạm vi |
| --- | --- |
| Phạm Quốc Đại | Web, frontend, database/migration, API, auth/storage, logging, deployment, adapter và tích hợp AI |
| Phan Nhật Huy | Dataset, parsing/knowledge extraction, embedding/RAG, Quality Gate/DQS, BKT, benchmark và nghiên cứu AI |

Lớp sản phẩm tiêu thụ contract của AI Core. Không tự sửa thuật toán/provider/schema/ngưỡng trong `ai_core/` để làm UI đẹp hơn hoặc ép học liệu thành accepted. Đề xuất thay đổi contract cần có version và phối hợp producer–consumer theo [hợp đồng tích hợp](../docs/ai/INTEGRATION_CONTRACT.md).

## 2. Thành phần

| Đường dẫn | Vai trò |
| --- | --- |
| `frontend/app/` | Next.js routes: trang chủ, tài liệu, dashboard, admin, auth |
| `frontend/components/`, `frontend/lib/` | Không gian học, context/state, API transport, nhãn/lỗi tiếng Việt, lưu cục bộ |
| `backend/app/api/v1/` | FastAPI endpoints, kiểm tra quyền và HTTP DTO |
| `backend/app/services/` | Điều phối nghiệp vụ, adapter Core, retrieval, cache, usage, review |
| `backend/app/db/models/` | ORM; khác với thư mục model weights `models/` ở gốc |
| `backend/app/workers/` | PDF worker và V2 worker độc lập |
| `database/migrations/versions/` | Alembic schema version dùng chung API/worker |
| `infra/docker/` | Image và Compose demo; backend/worker dùng chung image |
| `ai_core/` | Package AI độc lập; contract, thuật toán và nghiên cứu của Huy |

```mermaid
flowchart LR
  Browser[Next.js / trình duyệt] --> API[FastAPI / owner guard]
  API --> DB[(PostgreSQL + pgvector)]
  API --> Storage[PDF riêng tư]
  DB --> Worker[PDF / V2 worker]
  Redis[Redis wakeup] --> Worker
  Worker --> Core[AI Core qua adapter]
  Core --> Models[BGE / LLM được cấu hình]
  Worker --> DB
```

PostgreSQL giữ job bền vững. Redis hỗ trợ wakeup và auth rate limit; Redis không phải nơi lưu duy nhất của job. UI polling trạng thái đã lưu, không dùng timer để giả hoàn tất AI.

## 3. Nguồn dữ liệu và bất biến

- PDF, raw text, cleaned text chuẩn, chunk hash, evidence và source offsets phải giữ provenance. `display_text`/`display_quote` chỉ phục vụ trình bày.
- Trang bắt đầu từ 1; source offsets theo ký tự Python, half-open. Reader chuyển sang UTF-16 khi cần slice chuỗi JavaScript.
- Chunk hợp lệ về contract khác với học liệu vượt Quality Gate. Chỉ học liệu accepted được đưa vào luồng học tương ứng.
- Quiz cá nhân chấm ở máy chủ; không trả answer key trước nộp bài. Điểm, đáp án và BKT được commit nguyên tử, chống nộp lặp.
- Recall marks, SM-2 và ghi chú tự tạo trên trình duyệt không phải quan sát BKT đã xác thực.
- Confidence chưa đo là `null`; character integrity không phải độ chính xác OCR. Ghi chú được người duyệt xác minh không đồng nghĩa toàn bộ học liệu đã được cộng đồng kiểm chứng.

## 4. Nhóm migration

| Revision | Dữ liệu |
| --- | --- |
| 0001–0005 | Nền tảng, role, vector index, learning artifacts, Quiz/BKT |
| 0006–0009 | Trạng thái V2, durable queue, FTS index, Quiz submission V2 |
| 0010–0012 | Worker reliability, provider usage, thu hồi token qua token version |
| 0013 | Cache ngữ cảnh và telemetry task/cache |
| 0014 | Human review và phiên bản ghi chú |
| 0015 | Snapshot cộng đồng, bình chọn và lượt học |

Định nghĩa chi tiết nằm trong migration, không dùng bảng này để tự tạo schema bằng SQL thủ công.
