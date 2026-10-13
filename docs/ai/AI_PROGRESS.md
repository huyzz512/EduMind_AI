# Tiến độ triển khai AI Core

Ngày bắt đầu lượt triển khai: 13/10/2026 (Asia/Saigon).

Yêu cầu mới cho phép hoàn thiện liên tục toàn bộ Data & AI độc lập, cài
dependency phù hợp trong workspace venv và commit/push sau từng cập nhật đã
kiểm thử. Không triển khai frontend, REST API, database/migrations, storage
service, deployment hoặc Quiz Engine của Phạm Quốc Đại.

## Audit đã xác minh

- Workspace `D:\EduMind_AI`; working tree sạch trước thay đổi.
- Commit nền tảng `61c2071` trên `main` đã đồng bộ với GitHub.
- Có config, Pydantic contracts, validator metadata, CLI schema export và
  parser Protocol; chưa có PDF engine hoặc các thuật toán AI phía sau.
- Chạy lại toàn bộ suite: **82 passed in 0.34s**, không lỗi.
- `pip check`: `No broken requirements found.`
- Đã cài/import PyMuPDF **1.28.2** và NumPy **2.5.4** trong `.venv`; cập nhật
  dependency manifest/snapshot và marker cho integration tests opt-in.

## Công việc đang triển khai

| Nhóm | Trạng thái | Nghiệm thu |
| --- | --- | --- |
| Dataset, PDF parser, cleaner, chunker và traceability | Đang lập trình | PDF thật tự sinh → SourceChunk, checksum/offset/negative tests |
| LLM adapter, extraction, evidence và generation | Đang lập trình | Offline deterministic fixtures, schema/source/error tests |
| BGE adapter, local vector store, retrieval/RAG, Quality Gate | Đang lập trình | Local algorithm tests, DQS/hard validation, không tự tải model |
| BKT, recommendation, metrics, benchmark, CLI và bàn giao | Đang lập trình | Kiểm định toán, CLI tích hợp, reports và regression |

### Module BKT/recommendation đã có implementation

`contracts/learning.py`, `bkt/engine.py`, `recommendation/service.py`: engine
Bayes, replay theo learner/concept, primary-concept policy, Hamilton rounding,
seed và eligible-pool fallback. **25 test module đạt**; regression cùng 82 test
nền tảng: **107 passed in 0.41s**. Bao gồm test allocation integer lớn để kiểm
tra độ chính xác. Tham số/threshold mặc định vẫn là giả định chưa fit.

## Điều kiện cho nghiệm thu thực nghiệm

Chưa có PDF pilot/gold annotations trong repository. Chưa gọi Gemini hoặc tải
BGE-M3. API tính phí và model dung lượng lớn cần người dùng cung cấp quyền và
điều kiện riêng; các blocker này không chặn triển khai/test offline.

Tiếp tục từ source thực tế và cập nhật bảng này sau từng nhóm đã nghiệm thu.
Phân biệt `Implemented`, `Verified` và `Experimentally Validated`; fixture hoặc
mô phỏng không được dùng để báo đạt chỉ tiêu nghiên cứu.
