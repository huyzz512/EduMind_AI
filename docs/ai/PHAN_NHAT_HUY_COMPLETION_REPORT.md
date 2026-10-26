# Báo cáo hoàn thiện Data & AI — Phan Nhật Huy

Ngày cập nhật: 26/10/2026 (Asia/Saigon).

## A. Tổng quan

**24/24 mục deliverable AI Core Engineering đã có implementation/tài liệu và có
kiểm chứng offline phù hợp với phạm vi từng mục.** Đây là phép đếm checklist Phần
15 của super prompt, không phải phần trăm hoàn thành nghiên cứu/model production.
Embedding đã được chạy bằng local BGE-M3 pinned revision trên 47 chunks của PDF C.
Real Gemini đã tạo extraction cho cùng PDF và làm lộ lỗi quote/offset khi whitespace
bị chuẩn hóa; lỗi đã được sửa, có regression và post-fix online run đạt 4/4 units
valid, 4/4 exact evidence, 0 issue. Experimental Validation trên corpus/human gold
vẫn chờ điều kiện bên ngoài.

| # | Checklist | Evidence / mức kiểm chứng |
| --- | --- | --- |
| 1 | Dataset Management | JSON/JSONL importer, record diagnostics và workflow tests |
| 2 | Dataset Validator | Metadata/file/hash/rights/status/topic/page tests |
| 3 | PDF Parser text layer | PyMuPDF xử lý PDF tự sinh thực |
| 4 | Text Cleaning | Raw/clean preservation, verified noise và mapping tests |
| 5 | Structure-aware Chunker | Heading/paragraph/page/budgets/overlap tests |
| 6 | Source Traceability | Exact span roundtrip và unknown mapping tests |
| 7 | Knowledge Extraction | Service + deterministic provider/injected responses |
| 8 | Evidence Linking | Exact quote/document/page/span; unique whitespace realignment và fail-closed ambiguous match |
| 9 | Embedding Service | BGE adapter + real local CPU run: 47 vectors, 1024 dimensions, pinned revision |
| 10 | Local Vector Retrieval | NumPy exact search/filter/save/load tests |
| 11 | RAG Context Builder | Authorized scope, evidence và budgets tests |
| 12 | Structured Content Generators | Cả 5 loại chạy qua CLI và gate trên fixture |
| 13 | Quality Gate | Thêm mindmap concept/relation binding, MCQ answer-leak và duplicate hard gates |
| 14 | DQS | Independent basis tests cho đúng sáu trọng số |
| 15 | Duplicate Detection | Exact/normalized; historical accepted peers và quiz-bank content fingerprint |
| 16 | Concept Coverage | Set evaluator và reviewed gold-label metric fixtures |
| 17 | BKT Engine | Reference Bayes math, edge cases, isolated simulation |
| 18 | Recommendation Algorithm | Hamilton 60/30/10, seed, accepted-only pool, fallback |
| 19 | Evaluation Metrics | Explicit methods/counts/null, ranking metrics và label tests |
| 20 | Benchmark Runner | A/B/EduMind từ PDF, raw predictions/traces, JSON/CSV/Markdown |
| 21 | Offline AI Core CLI | Từng stage và complete demo được chạy/test |
| 22 | Unit/Integration Tests | AI 308 passed/2 opt-in skipped; backend 77 passed; frontend 12 contracts + typecheck |
| 23 | Integration Contract | 30 schema, 12 examples, Python call sites và consumer requirements |
| 24 | Thuật toán/Research Report | Protocol, architecture, guides và report đủ 12 phần |

Không còn tác vụ lập trình độc lập trong checklist đang được coi là blocker do
thiếu backend. Các bước real-model/human evaluation và tích hợp vẫn mở; không có
tuyên bố hoàn thành 100% toàn bộ dự án hoặc đạt research targets.

## B. Kết quả kỹ thuật theo module

Paths dưới đây tương đối với `ai_core/edumind_ai_core/`.

| Module/path | Input → output; thuật toán | Tests | Verification / limitations |
| --- | --- | --- | --- |
| `dataset/{validation,files,splitting}.py` | JSON/JSONL + materialized PDF → manifest/file reports/split; SHA-256 và connected groups | test_dataset, test_dataset_files | Verified local; quyền là quyết định caller, near-duplicate cần reviewed groups |
| `parsing/pymupdf_parser.py` | bytes/Path + reference → pages/blocks/metadata/diagnostics | test_pdf_pipeline, test_document_contracts | Real synthetic PDFs; OCR chưa có, layout chưa bảo đảm |
| `cleaning/text.py` | parsed → raw+cleaned model; NFC/whitespace/boundary suggestions | test_pdf_pipeline | Verified; changed offsets có unknown mapping |
| `chunking/structure.py`, `pipeline.py` | cleaned → chunks; structure/paragraph/token budgets + stable IDs | test_pdf_pipeline | Verified; whitespace words không phải model tokens |
| `providers/{base,fixture,gemini,structured}.py` | versioned requests → text/schema/metadata/errors | test_providers, test_real_gemini | Injected HTTP verified; bounded real Gemini E2E smoke pass đến Quality Gate |
| `knowledge/{extraction,normalization}.py`, `evidence/linking.py` | chunks → concepts/units/evidence/issues | test_knowledge | Fixture verified; paraphrases cần independent support review |
| `embeddings/service.py` | texts → validated dense vectors + metadata | test_embeddings + local run | BGE-M3 revision pinned, CPU inference 47/47 chunks verified |
| `retrieval/{store,service}.py` | vectors/query/scope → ranked hits/RAGContext | test_retrieval | Local NumPy verified; pgvector/auth caller thuộc Đại |
| `generation/services.py`, `contracts/content.py` | valid knowledge + context → typed candidate | test_generation_quality, test_cli_workflows | 5 artifact kinds fixture verified; real inference pending |
| `quality/{validation,scoring,duplicates,service}.py` | all candidates/source/reference scope → results/report | test_generation_quality, test_quality_negative | Hard failures/uncertainty/DQS verified; semantic judge và threshold calibration pending |
| `bkt/engine.py` | parameters/observations/prior → posterior/mastery | test_learning | Mathematical verification; chưa fit parameters hoặc learner study |
| `recommendation/service.py` | approved pool/mastery/request → IDs/counts/fallback | test_learning, test_cli_workflows | Seed/Hamilton/edge cases verified; không tạo Quiz Session |
| `evaluation/{gold,metrics,benchmark}.py` | gold/qrels/manifest/config → metrics và experiment outputs | test_evaluation, test_benchmark | Fixture + labelled fixture verified; target-corpus benchmark pending |
| `cli/`, `__main__.py` | terminal files/config → JSON/JSONL/Markdown exports | test_cli, test_cli_workflows | End-to-end terminal verified; real mode requires explicit prerequisites |
| `contracts/catalog.py` | Pydantic → schema/examples | test_handover_contracts, test_cli | 30 current schema snapshots + 12 payloads validate |

## C. Kết quả kiểm thử

AI suite: **310 collected = 308 passed + 0 failed + 2 skipped**.
Hai default-suite skips: real BGE CPU smoke và opt-in real Gemini extraction smoke.
Backend suite: **77 passed**. Frontend: **12 contract tests passed** và TypeScript
typecheck passed. Opt-in real BGE suite: **17 passed**. Default suite không tải model
hoặc gọi paid API.
82 tests nền tảng vẫn nằm trong regression.
Test count tăng từ baseline audit 255 passed/1 skipped; không bỏ test để tăng pass.

Offline integrations gồm PDF → chunks; extraction/evidence; local index → RAG;
năm generators → Quality Gate; BKT → recommendation; A/B/EduMind → reports; CLI
subprocess và từng stage. Schemas/examples được parse lại theo model hiện tại.

`pip check`: No broken requirements found. Môi trường thực: Python3.13.12 AMD64,
PyMuPDF1.28.2, NumPy2.5.4, Pydantic2.14.1, pytest9.1.1. Không kết luận compatibility
cho mọi platform. Backend API/DB được kiểm bằng SQLite isolation; production deployment
và pgvector staging chưa được nghiệm thu.

## D. Kết quả nghiên cứu

Đã có gold annotation/evaluation framework, source audits và tất cả metric theo
protocol. Runner lưu config/source hashes/versions/prompt/raw predictions/failures,
call/attempt/token usage khi có và export JSON/CSV/Markdown. Baseline A/B/EduMind
đã thực thi trong fixture tests. Labeled fixture kiểm chứng toán Recall/MRR và
đọc reviewer correctness/coverage; không được gọi các nhãn này là human research gold.
`benchmark-evaluate` hỗ trợ review sau inference trên saved outputs, kiểm fingerprint
answer/citations và rubric để không áp nhãn cũ cho câu trả lời mới; không gọi lại API.

PDF C mục tiêu thử lỗi đã được cung cấp; human gold chưa có. Real BGE local run đã pass;
Gemini benchmark có human labels chưa chạy. Research baselines/target metrics/API cost/
learner outcomes: **NOT YET EVALUATED**.
Report đầy đủ tại [AI_RESEARCH_REPORT.md](../../research/reports/AI_RESEARCH_REPORT.md).

## E. Phối hợp với Phạm Quốc Đại

Đại gọi `PDFPipeline.run_input`, `KnowledgeExtractionService.extract`,
`RetrievalService`/`SourceAwareRAGService`, các generators, `QualityGateService`,
`BKTService.update` và `RecommendationService.recommend`. Áp dụng JSON Schemas và
review version compatibility tại [INTEGRATION_CONTRACT.md](INTEGRATION_CONTRACT.md).

Backend hiện đã nối generation/Quality Gate, persistence, accepted-only serving, quiz
và BKT transaction. Lượt này bổ sung historical accepted peers cho duplicate gate,
content fingerprint cho quiz bank và cấu hình `APP_DEBUG` tránh va chạm biến host.
Pgvector staging, worker orchestration, deployment/monitoring và calibration vẫn mở.

## F. Điều kiện người dùng cần cung cấp

1. Corpus PDF có quyền sử dụng và các quyết định permission được ghi lại.
2. Phê duyệt ngân sách/phạm vi trước khi chạy Gemini benchmark nhiều request.
3. Consent cụ thể và ngân sách trước mọi Gemini benchmark/lần gửi corpus tiếp theo.
4. Human gold labels, reviewer references, rubric và frozen development/test split.
5. Review/calibrate thresholds/BKT assumptions; xem xét benchmark/error analysis.

Thiếu các điều kiện này không ngăn triển khai offline; các module tương ứng đã có
implementation/test mode và hướng dẫn real mode. OCR engine vẫn là khả năng bổ
sung khi corpus scan yêu cầu, không được giả thành đã hoạt động.

## G. Hướng dẫn chạy

Chạy từ repository root, output phải là đường dẫn mới:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest ai_core/tests -q
& '.\.venv\Scripts\python.exe' -m edumind_ai_core demo --output data/exports/demo-001
```

[CLI_GUIDE.md](CLI_GUIDE.md) cung cấp lệnh cụ thể cho PDF pipeline, extraction,
embedding/RAG, cả năm generator types, quality, BKT, recommendation, benchmark và
export/report; workflow đó đã được test theo đúng parser/inputs. Real-provider
commands là opt-in templates, chưa phải các experiment đã chạy.

Demo terminal cuối đã chạy ở `data/exports/offline-20261016-final` (ignored). Có đủ
parsed/chunks/knowledge/evidence/retrieval/candidates/quality/mastery/recommendation/
benchmark outputs và Markdown report. Không generation failure; 5 candidates được
fixture gate accepted. Không dùng kết quả này để chứng minh quality ngoài fixture.

## H. Kết luận nghiệm thu

1. AI Core Engineering đủ checklist 24 deliverables với evidence offline nêu trên.
2. PDF synthetic thực, local processing/search/quality math và BKT/selection đã chạy.
3. Extraction/generation trong default suite dùng deterministic provider; Gemini
   có artifact real pre/post-fix (post-fix 4/4 valid) và BGE-M3 đã chạy local thật
   trên toàn bộ 47 chunks.
4. Chờ real models, pilot corpus và human gold cho nghiệm thu thực nghiệm.
5. Đại tiếp nhận API/database/vector adapter/transactions/UI/deployment.
6. Có thể bắt đầu tích hợp service contracts; chưa coi production/model research
   validation đã xong. Gates/parameters hiện uncalibrated cần review theo protocol.

Git được commit/push riêng sau từng nhóm nghiệm thu; lịch sử cụ thể xem
`git log --oneline` và [AI_PROGRESS.md](AI_PROGRESS.md).
