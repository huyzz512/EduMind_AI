# AI Pipeline v2 — hợp đồng tích hợp cho Đại

Ngày bàn giao: 29/10/2026. Đây là module **opt-in** trong `ai_core/edumind_ai_core/v2/`; API và pipeline v1 không bị thay thế tự động. Đọc Pydantic models trong `v2/contracts.py` như nguồn sự thật về trường, kiểu và ràng buộc. Chưa bật v2 cho người dùng thật cho tới khi platform và gold evaluation đạt cổng phát hành của `BIG_UPDATE_AI_PIPELINE_V2.md`.

## Luồng bắt buộc

1. Backend xác thực user, quyền đối với document, quyền đưa trích đoạn tới AI ngoài và `document_hash` hiện tại. Không lấy `authorized_document_ids` hoặc `allow_external_processing` trực tiếp từ client mà không kiểm chứng.
2. Document worker tạo các `SourceChunk` bất biến, embedding, rồi gọi `KnowledgePreparer.prepare(PreparationInput)`. `PreparationIdentity.cache_key` gồm document ID/hash, chunking version, embedding revision, extraction model/prompt và contract/pipeline version. Repository phải lưu nguyên tử, có unique key và lock/idempotency phân tán; `MemoryPreparationRepository` chỉ phục vụ test và **không** chống hai worker cùng gọi provider.
3. Generation worker đọc `PreparationOutput` tương thích phiên bản. Với QA, gọi `HybridRetriever.retrieve` với document IDs đã ACL trong SQL, `source_revision=document_hash`, model token counter và reranker đã warm. `ScopedDenseSearcher` và `ScopedLexicalSearcher` đều phải lọc owner/document trong truy vấn SQL trước khi trả top 20; kiểm tra scope lần nữa trong Python không thay thế ACL SQL. PostgreSQL FTS adapter, pgvector adapter và local model deployment thuộc Đại.
4. Gọi `TaskSpecificGenerator.generate` cho summary/flashcard/mindmap/QA hoặc `generate_mcq_batch` cho quiz nhiều câu. Cần `TaskProvider`, `GeminiTokenCounter` đúng model, profiles theo task và `QualityRunner(QualityGateV2(judge, critic), reviser)`; nếu không có judge/critic, kết quả là `needs_review`, không được phục vụ.
5. Lưu `GenerationOutput.artifact`, `validation`, `provider_runs` thành một transaction tương ứng job. Chỉ serve bằng `public_artifact(artifact, validation)` khi status `accepted`; đáp án và lời giải MCQ phải nằm trong API nội bộ/teacher/submission flow, không đưa vào pre-submission response. Backend cần kiểm tra quyền một lần nữa khi GET artifact.

## Mapping dữ liệu và phiên bản

| AI Core | Persistence/API do Đại thực hiện | Ghi chú |
|---|---|---|
| `PreparationIdentity` | `document_ai_states`, unique preparation identity | Invalidate khi hash/chunk/model/prompt/contract đổi. |
| `PreparationOutput.units/evidence` | `knowledge_units`, `evidence_references` | Lưu JSON có version, stable content/quote SHA-256, page và half-open character offsets. |
| `HybridContext` | Retrieval run/trace | `source_revision` phải bằng document hash; cache key còn gồm model revisions, task, scope và budget. |
| `Artifact` + `ValidationResult` | Artifacts + generation run | Lưu cả reject/needs-review để audit, không serve như thành phẩm. |
| `ProviderMetadata` | `generation_runs` | Model, prompt_version, latency_ms, attempts, input/output tokens, response ID; không lưu key hoặc raw provider body. |
| `AIErrorV2` qua `error_from_exception` | Job error + HTTP response | Chỉ `code`, `stage`, `retryable`, `safe_detail`; không trả exception/raw upstream text. |

`KnowledgeUnit`/`EvidenceReference` bên trong wrapper v2 vẫn dùng schema v1 `0.1.0`; wrapper, preparation identity và artifact dùng `2.0.0`. Đừng ép một version cho mọi tầng. Trang đánh số từ 1; offset ký tự Python `[start:end)`, không phải byte UTF-8. Kiểm tra định dạng khi lưu/đọc lại để tránh Pydantic `model_copy` làm mất validation ngoài boundary.

## Retry, token và serving

- `TaskProvider` mặc định background retry = 0; worker của Đại sở hữu tối đa 2 lần retry có backoff/jitter/Retry-After. QA cho phép tối đa 1 inline retry. Không lồng worker retry với provider retry mà không tính tổng attempt/cost.
- `GeminiTokenCounter.count_request` dùng `models.countTokens` trên cấu trúc request thật (system instruction và user content); `check_request_budget` chặn khi input vượt `context_tokens` hoặc input + `max_output_tokens` vượt `context_window_tokens`. Schema JSON và future thinking/output không nằm trong token count; đo usageMetadata thực tế và hiệu chỉnh profile qua benchmark.
- Profile mặc định là điểm khởi đầu, không phải tối ưu đã chứng minh. Model có thể thay đổi; pin ID/revision và kiểm tra availability trước rollout. Quota/rate limit và error upstream cần mapping tại job/API, không trả generic 500.
- `public_artifact` chỉ tạo safe view; việc ngăn học viên truy cập trực tiếp DB, endpoint chấm điểm hoặc artifact nội bộ vẫn là trách nhiệm platform.

## Chỗ chưa tương thích / việc Đại cần làm

- Chưa có DB migrations, PostgreSQL repository, SQL-scoped dense/FTS adapters, Redis queue, worker heartbeat/recovery, API v2, feature flag, frontend progress/cancel/retry, readiness và rollback. V2 chưa được nối vào ứng dụng đang chạy.
- `LocalFlagReranker` cần FlagEmbedding và model cross-encoder pinned sẵn trong local path; chưa xác thực mô hình/tốc độ trên máy triển khai. Không tự tải model trong request.
- Preparation hiện tái sử dụng v1 extraction strict-extractive (tối đa 8 units mỗi batch), sau đó cho generation paraphrase qua semantic gate. Với PDF dài/phức tạp phải đánh giá coverage; không giả định extraction đã đầy đủ.
- `QualityGateV2` là rule + model judge/critic; điểm số model chưa calibrated trên gold set. Không coi trạng thái accepted là bằng chứng tỷ lệ hallucination production dưới 1%.
- Mỗi request phải truyền `authorized_document_ids` đã kiểm chứng. `GenerationScope.chapter/topic` lọc source/units trong AI Core, nhưng platform phải kiểm soát document ownership và source freshness.

## Hợp đồng kiểm thử chung

Chạy offline: `D:\EduMind_AI\.venv\Scripts\python.exe -m pytest ai_core/tests -q`. Smoke thật: chạy `ai_core/tests/test_real_gemini.py` với `EDUMIND_RUN_REAL_GEMINI=1` và khóa Gemini được nạp trong process, chỉ dùng dữ liệu tổng hợp. Không bật marker thật trong CI mặc định. Trước release cần test migration, concurrency/idempotency, ACL xuyên tenant, worker recovery, serving MCQ, rollback, load P95 và đánh giá mù có người chấm trên PDF thực.

Benchmark CLI: `python -m edumind_ai_core.v2.evaluation <manifest.json> <output_dir_mới>`. `gold_ref` của case đã human-reviewed là đường dẫn tương đối với thư mục manifest, phải tồn tại và khớp `gold_sha256`; case còn draft không được tính vào `gold_coverage`. CLI từ chối ghi đè report cũ.
