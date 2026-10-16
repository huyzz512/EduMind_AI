# Tiến độ triển khai AI Core

## Cập nhật tiếp tục — 16/10/2026

Đã xác minh baseline hiện tại: **255 passed, 1 skipped**. Dataset JSON/JSONL,
file status validation đã có implementation; báo cáo chat trước đó đánh dấu
thiếu phần này chưa chính xác. Đã bổ sung gold annotation schemas, kiểm tra
document/hash leakage, human review records và metric có mẫu số/phương pháp rõ.
Thứ tự tiếp theo: benchmark runner/baselines → CLI end-to-end → coverage tests
và real-provider smoke test opt-in → contracts/schema exports → handover/research.
Mỗi nhóm nghiệm thu được commit và push riêng theo yêu cầu người dùng.

Nghiệm thu nhóm evaluation: `python -m pytest ai_core/tests -q` →
**266 passed, 1 skipped**; chưa có gold dataset nghiên cứu hoặc inference thật.

Nhóm benchmark: runner A/B/EduMind chạy trên PDF fixture thực, ghi raw prediction,
provider traces, version/config, lỗi, JSON/CSV/Markdown và các metric có scope rõ.
Giới hạn calls, quyền, hash, split và chế độ fixture/real được kiểm tra. Full suite:
**270 passed, 1 skipped**. Chưa chạy benchmark nghiên cứu với Gemini/BGE/gold thật.

Nhóm CLI: đã có lệnh cho dataset/PDF/knowledge/embedding/retrieval/generation/
quality/BKT/recommendation/benchmark/report và demo end-to-end. Test gọi từng
lệnh riêng, toàn bộ 5 loại học liệu và workflow subprocess. Fixture MCQ/mindmap
đã sửa đồng bộ concept/knowledge/evidence IDs để gate kiểm tra chính xác.
Thêm extra embedding tùy chọn (chưa cài dependency nặng/model). Hướng dẫn tại
`CLI_GUIDE.md`; chỉ explicit real mode và quyền gọi API mới mở provider thật.

Nghiệm thu CLI: **275 passed, 1 skipped**. Chạy terminal thực:
`python -m edumind_ai_core demo --output data/exports/offline-20261016-001`
exit 0; 5 candidates, không generation failure. Các output là fixture/simulation,
được Git ignore, không phải benchmark corpus mục tiêu.

Nhóm kiểm định: thêm negative tests citation/MCQ/contradiction/uncertain grounding,
semantic similarity với xác nhận/khác nghĩa, và từng trọng số DQS. Gold quote được
đối chiếu trang/hash thực bằng API và `gold-validate`; benchmark dùng nhãn khác
chunker, label correctness/coverage riêng và chặn gold giả trước inference.
EduMind benchmark theo đúng thứ tự extract → embedding/retrieval → generation.
Gemini adapter giới hạn byte request; smoke extraction API thật opt-in đã có.
Full suite: **291 passed, 2 skipped** (Gemini/BGE chưa được bật). `pip check` sạch.

Nhóm integration: thêm DocumentInput và PDFPipeline.run_input kiểm tra quyền trước
parse; registry **30 JSON Schemas**, **12 payload examples** được sinh từ pipeline
fixture và kiểm định lại qua model. INTEGRATION_CONTRACT.md đã thay tài liệu đề xuất
cũ bằng contract hiện có, error cases, Python call sites và việc Đại tiếp nhận.
Full suite: **294 passed, 2 skipped**.

Review bổ sung: human labels của benchmark được buộc vào fingerprint answer/citations
và đúng rubric version, tránh áp label cũ cho output mới khi chạy lại cùng query ID.
Test stale-label đã được bổ sung; schema HumanEvaluationRecord cập nhật tương ứng.

Đã bổ sung saved-run human evaluation (`benchmark-evaluate`) để người đánh giá chấm
raw predictions sau inference rồi tính metric mà không sinh câu trả lời mới/chi phí
mới. Fingerprint/rubric/annotation coverage được kiểm tra. Targeted benchmark tests:
**5 passed**. Tài liệu hướng dẫn có workflow annotation sau inference.

Các đoạn dưới đây là nhật ký lịch sử ngày 13/10, không phải trạng thái mới nhất.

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
