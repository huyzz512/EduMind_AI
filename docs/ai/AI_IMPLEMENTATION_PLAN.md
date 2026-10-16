# Kế hoạch triển khai Data & AI

> Ghi chú trạng thái 16/10/2026: đây là kế hoạch gốc ngày 13/10, các bảng "chưa
> thực hiện" bên dưới mô tả thời điểm lập kế hoạch. Trạng thái đã nghiệm thu hiện
> tại ở [AI_PROGRESS.md](AI_PROGRESS.md) và
> [PHAN_NHAT_HUY_COMPLETION_REPORT.md](PHAN_NHAT_HUY_COMPLETION_REPORT.md).
> PDF/extraction/RAG/generation/gate/BKT/evaluation/benchmark/CLI nay đã có code
> và offline tests; real Gemini/BGE/human corpus vẫn chưa được đánh giá.

Ngày lập: 13/10/2026 (Asia/Saigon). Căn cứ: master prompt, bản thuyết minh đã đọc và [kế hoạch chung](../IMPLEMENTATION_PLAN.md). Kế hoạch này chi tiết phần của Phan Nhật Huy; không thay thế nhiệm vụ product/integration của Phạm Quốc Đại. Chưa ấn định lịch hoặc thời lượng Sprint.

## 1. Phần thực hiện ngay

| Hạng mục | Phạm vi bàn giao ban đầu | Phần chưa thực hiện |
| --- | --- | --- |
| Phase 0 | Inspection, ownership, architecture, 13 nhóm contract, dependency matrix | Chưa thống nhất product contracts với Đại |
| Python package | `edumind_ai_core` độc lập, version 0.1.0, type hints, pytest setup | Chưa có backend/frontend/deployment |
| Cấu hình | Environment, validation, default cấu hình có version; không nhận credentials | Chưa có LLM Gateway hoặc sử dụng cấu hình để chạy model |
| Parsing contracts | DocumentReference, pages/blocks/diagnostics và ParsedDocument | Chưa mở hoặc trích xuất PDF thật |
| Parser interface | Protocol nhận reference và nguồn do caller cung cấp | Chưa có PyMuPDF implementation hoặc OCR |
| Dataset | Manifest metadata, validator thuần, thống kê và phát hiện duplicate theo hash đã khai báo | Chưa thu thập PDF, hash bytes thật, chia tập tự động hoặc xuất báo cáo nghiên cứu thật |
| CLI/schema exports | `validate-manifest`, `export-schemas`, manifest rỗng và sáu JSON Schemas hiện có | Chưa có CLI PDF processing hoặc benchmark runner |
| Kiểm thử | Schema, config, manifest và consistency rules bằng dữ liệu nhỏ có ghi là fixture | Chưa có benchmark, suy luận AI, OCR hoặc integration DB/API |

Kết quả kiểm thử chỉ được báo sau khi lệnh thực sự chạy. Lệnh và cách chuẩn bị môi trường ở `ai_core/README.md`; dependency thực tế nằm ở `ai_core/pyproject.toml`. Không nhận unit test fixture là kết quả PDF parsing hoặc nghiên cứu.

Kiểm chứng trên workspace `.venv`, CPython 3.13.12 AMD64: `python -m pytest ai_core/tests -q` chạy **82 tests passed** với Pydantic 2.14.1, pydantic-core 2.50.1 và pytest 9.1.1. Đây là kiểm định nền tảng độc lập; chưa kiểm chứng PyMuPDF/OCR/model/database. Báo cáo lệnh và giới hạn ở [PHASE0_VALIDATION_REPORT.md](PHASE0_VALIDATION_REPORT.md).

## 2. Phase 0 — Repository Inspection & AI Architecture

Đọc working tree và tài liệu, xác định chưa có AI module để kế thừa, kiểm tra interpreter thật và tạo package riêng. Bốn tài liệu bàn giao là [AI_ARCHITECTURE.md](AI_ARCHITECTURE.md), [AI_IMPLEMENTATION_PLAN.md](AI_IMPLEMENTATION_PLAN.md), [INTEGRATION_CONTRACT.md](INTEGRATION_CONTRACT.md), [DEPENDENCIES.md](DEPENDENCIES.md).

Điều kiện hoàn thành: trạng thái hiện có/tương lai được ghi rõ; ownership bao phủ AI/product/shared; 13 nhóm contract có type/required/rule/input/output/error/version/producer/consumer/missing-data; dependency tối thiểu tách khỏi stack tương lai; không thay code dùng chung. Contract schema hiện tại là nội bộ package, chưa coi là API đã được hai thành viên duyệt.

## 3. Phase 1 — Dataset & PDF Processing

Tiếp theo phần nền tảng: triển khai `PyMuPDFParser` theo Protocol, validation bytes/path, SHA-256 từ bytes thật, metadata/page count, raw text từng trang, block order, BBox và parsing diagnostics. Storage vẫn do caller cấp; parser không tự tải URL hoặc truy cập bucket. PDF rỗng/hỏng/password có lỗi rõ ràng. Text layer rỗng đánh dấu `needs_ocr`; chỉ chạy OCR khi opt-in và môi trường đã kiểm tra.

Sau parser, triển khai cleaning bằng hàm riêng cho Unicode, whitespace, newline, ký tự lỗi, header/footer lặp và duplicate. Lưu raw/clean riêng; mapping đổi offset không tái sử dụng offset cũ. Chunker dùng heading/section/paragraph/page/token budget, có fallback size và overlap cấu hình; chunk ID xác định từ source fingerprint, source span và version quy tắc. Giữ page range, source block IDs, source spans, token count, parser/chunker version.

Dataset: bổ sung CLI chuẩn bị manifest, checksum/file validation, báo cáo JSON/CSV, deterministic split document/chapter với seed/phương pháp ghi lại. Kiểm tra gần trùng giữa development/test trước đóng băng test; metadata validator hiện tại chỉ phát hiện hash trùng, chưa chứng minh không leakage.

Nghiệm thu: PDF hợp lệ → ParsedDocument → CleanDocument → SourceChunk mà không cần API/DB; mỗi chunk truy được trang/nguồn. Fixtures gồm một/nhiều trang, tiếng Việt, heading/paragraph, header/footer, scan, file rỗng và PDF hỏng. Kiểm tra không mất paragraph quan trọng, thứ tự trang, chunk rỗng, provenance và lỗi. PyMuPDF compatibility được xác minh trong venv trước coi parser hoạt động. Ghi riêng layout nhiều cột/bảng/sơ đồ chưa đáng tin cậy.

Phối hợp Đại: document ID/reference, storage materialization, job status/error mapping, parser limits, contract version. Không cần Docker hoặc migration để nghiệm thu thuật toán độc lập.

## 4. Phase 2 — Knowledge Extraction & RAG

Xây LLM/embedding provider interfaces, structured-output JSON Schema cho concept/definition/fact/relation/procedure; prompt version, timeout, retry giới hạn, latency/token usage và error classes. Khi chưa có key dùng mock để kiểm tra logic. Extraction không âm thầm tự thêm evidence hoặc sửa JSON thành kết quả được coi là đúng.

Evidence validation có ba mức riêng: reference tồn tại, có liên quan, thực sự hỗ trợ phát biểu. Chuẩn hóa alias giữ provenance; similarity không đủ để gộp concept. Unit thiếu hỗ trợ là `unsupported` hoặc `needs_review`.

Chạy BGE-M3 thật trên môi trường được xác minh; dimension/version/normalization phải khớp vector index. Triển khai batch embedding, retrieval có document/concept filters, top-k, score/rank/model metadata; context token budget và source evidence có thật. RAG thiếu context trả trạng thái rõ ràng. Hybrid retrieval chỉ thêm sau benchmark chứng minh nhu cầu.

Nghiệm thu: unit đúng schema và truy được source; evidence sai bị chặn; vector thật khi môi trường hỗ trợ; metadata không trộn model config; retrieval development có nhãn và lỗi có thể giải thích. In-memory store/mock phục vụ unit test, không được báo như benchmark pgvector/Gemini thật.

Phối hợp Đại: vector repository adapter, access filters, schema/version và nguồn context. Không xây REST API. AI learning candidate generator chỉ thực hiện sau thống nhất contract với Đại.

## 5. Phase 3 — Quality Gate & DQS

Triển khai hard schema/evidence validation trước scoring, grounding supported/unsupported/uncertain, completeness/consistency, exact và semantic duplicate, concept coverage theo tập. DQS đúng sáu trọng số 0.25/0.20/0.20/0.15/0.10/0.10. Metric chưa tính là `not_evaluated`; coverage không áp dụng ở cấp câu thì chưa có DQS chuẩn cho câu đó, trừ quy tắc tập đã được tài liệu hóa.

Nghiệm thu: JSON/schema/evidence sai hoặc mâu thuẫn nghiêm trọng không accepted; phân biệt `accepted/rejected/needs_review`; test công thức, trùng hoàn toàn/cùng ý/khác concept, grounding và thiếu dữ liệu. Report bao gồm mọi candidate, số accepted/rejected/review, nguyên nhân, sample size và mẫu số; không chỉ báo học liệu qua gate. Automated judge đối chiếu gold của người đánh giá; threshold hiệu chỉnh trên development, đóng băng trước test.

Phối hợp Đại: cấu trúc candidate/artifact version, nơi lưu validation report và cách UI phục vụ học liệu đã duyệt.

## 6. Phase 4 — BKT & Personalization Algorithms

Hàm thuần nhận prior mastery `p`, slip `s`, guess `g`, transition `t`:

```text
Đúng: posterior = p(1-s) / [p(1-s) + (1-p)g]
Sai:  posterior = ps / [ps + (1-p)(1-g)]
mastery_next = posterior + (1-posterior)t
P(correct) = p(1-s) + (1-p)g
```

Tất cả tham số thuộc [0,1]; mẫu số 0 trả lỗi có định nghĩa, không NaN. Triển khai `posterior_mastery`, `update_mastery`, `predict_correct_probability`, `get_mastery_category`. Tham số chưa fit công bố là giả định; learner ID chỉ là khóa giả danh hóa.

Recommendation có thresholds cấu hình, tỷ lệ mục tiêu 60% yếu/30% trung bình/10% khá, quy tắc làm tròn và fallback thiếu câu. Kết quả báo phân phối thực, không hứa đúng tỷ lệ với pool nhỏ. Seed làm lựa chọn tái lập.

Nghiệm thu: chuỗi toàn đúng/toàn sai/xen kẽ, cold-start, biên tham số, denominator zero, không có probability ngoài [0,1], selection không lặp và fallback rõ ràng. Mô phỏng kiểm định thuật toán, không chứng minh người học tiến bộ.

Phối hợp Đại: primary concept cho câu nhiều concept, observation ID, parameter version, timestamp, transaction/idempotency khi lưu answer và mastery. Huy không xây Quiz Engine hoặc quản lý session.

## 7. Phase 5 — Benchmark, Evaluation & Research Report

RQ1 preprocessing/extraction; RQ2 KB/RAG về nguồn và correctness; RQ3 Quality Gate; RQ4 quality–yield–cost–latency; RQ5 hành vi BKT/recommendation trên kiểm thử.

Baseline A: text → LLM. Baseline B: chunk → retrieval → LLM. EduMind: cleaning → structured chunk → extraction → evidence → RAG → gate. Dùng cùng nguồn/model/ngân sách; phân biệt điều kiện cấu hình. Runner lưu raw predictions, validators, errors, seed, dataset/pipeline/prompt/model versions, timestamps, metric numerator/denominator; xuất JSON/CSV/Markdown. Thông báo ước lượng và có chấp thuận trước benchmark API hàng loạt phát sinh phí.

Gold flashcard/MCQ/Q-A-Evidence/concept reference có rubric và human review; test độc lập không chọn prompt/threshold. Mỗi metric ghi ý nghĩa, đơn vị, tử số, mẫu số, cách xử lý không xác định, dữ liệu, cách đo và hạn chế. Retrieval Recall@k/MRR chỉ tính khi có nhãn phù hợp; API cost là chưa đo nếu không có usage/price data kiểm chứng.

Nghiệm thu: benchmark chạy trên dataset thật đủ quyền; số liệu truy lại được raw predictions, label và cấu hình; báo sample size, rejected candidates, failures và chi phí/latency. Confidence interval/bootstrap chỉ dùng khi cỡ mẫu và phương pháp phù hợp. Chưa chạy thì ghi `Chưa đánh giá`, không tạo bảng số hoặc biểu đồ giả.

## 8. Quy mô và mục tiêu — chưa phải kết quả

| Dữ liệu pilot | Mục tiêu |
| --- | --- |
| PDF/trang | 8–10 / khoảng 180–250 |
| Source chunks | 800–1.200 |
| Knowledge units | 400–700 |
| Gold flashcards | 150–200 |
| Gold MCQ | 120–150 |
| Q-A-Evidence triples | 80–100 |
| Learner interactions | Mô phỏng hoặc giả danh hóa |

| Metric | Mục tiêu MVP | Trạng thái |
| --- | --- | --- |
| Source Coverage | ≥ 90% | Chưa đánh giá |
| Duplicate Rate | ≤ 5% | Chưa đánh giá |
| Correctness | ≥ 85% | Chưa đánh giá |
| Groundedness | ≥ 90% | Chưa đánh giá |
| Invalid Schema Rate | ≤ 2% | Chưa đánh giá |
| Concept Coverage | ≥ 80% | Chưa đánh giá |
| Weak-topic Selection Rate | Mục tiêu 60% | Chưa đánh giá |

## 9. Liên hệ với kế hoạch chung và Git

| Phase AI | Sprint chung tương ứng | Điểm tích hợp do Đại thực hiện |
| --- | --- | --- |
| 0 và 1 | Sprint 1 | Storage, job, document/chunk persistence |
| 2 | Sprint 2 | Vector DB và search/RAG API |
| 3 | Sprint 3 | Candidate persistence, học liệu đã duyệt |
| 4 | Sprint 4 | Quiz observation, mastery và recommendation API/UI |
| 5 | Xuyên suốt; báo cáo cuối Sprint 5 | Demo/deployment/hardening và log hệ thống |

Gold protocol và split bắt đầu từ Phase 1; không chờ Phase 5 mới tách test. Sau mỗi module, ghi file thay đổi, thuật toán, contract, lệnh/kết quả test thực, giới hạn, yêu cầu Đại và bước tiếp theo. Git giữ working tree hiện có; không discard/reset/rebase/force push hoặc tự commit/push. Nhánh AI riêng được dùng sau khi nhóm thống nhất workflow.
