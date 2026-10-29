# Báo cáo triển khai AI Core Pipeline v2 — Phan Nhật Huy

Ngày: 29/10/2026. Phạm vi: `ai_core/` và tài liệu bàn giao; **không** sửa database, backend API/worker, frontend, Docker, dữ liệu người dùng hay production. V2 được thêm theo cơ chế opt-in; v1 vẫn là luồng ứng dụng hiện tại. Đối chiếu với `docs/BIG_UPDATE_AI_PIPELINE_V2.md` và execution order đính kèm.

## Ma trận nhiệm vụ

| Task | Module/File | Implemented | Tests | Status | Blocker |
|---|---|---|---|---|---|
| 01 — Contracts v2 | `v2/contracts.py`, `contracts/errors.py` | Contract version 2.0.0 cho preparation, scope, 5 payload, artifact, claim, gate; SHA-256/lineage; error serialization an toàn | `test_v2_pipeline.py` | Code xong, chờ review API/DB | Chưa có platform mapping/migration do Đại phụ trách |
| 02 — Provider/token/profile | `v2/provider.py`, `providers/gemini.py` | Profile theo task, thinking level, official countTokens cho request thực, input/output budget, provider metadata và taxonomy; retry QA tối đa 1, background mặc định 0 | Unit mock + real synthetic smoke | Code và smoke qua, chưa tune | Quota/model availability/cost production chưa benchmark |
| 03 — Hybrid retrieval | `v2/retrieval.py` | Dense + lexical top-20 interfaces, RRF, local cross-encoder adapter, diversity, token-aware context, revision cache key, source freshness check | RRF/scope/cache/diversity/budget tests | AI logic xong, chưa tích hợp production | SQL ACL-scoped pgvector/FTS adapter của Đại; local reranker weights chưa xác thực |
| 04 — Versioned extraction | `v2/preparation.py` | Batch tối đa 8 chunks + token budget; v1 extractive validation; IDs ổn định qua nhiều batch; repository interface; consent/version key | Fixture once/cache/consent, multi-batch repeated IDs | AI logic xong, chưa có durable once-only | PostgreSQL repository + distributed lock/idempotency của Đại; PDF dài cần coverage eval |
| 05 — Five generation pipelines | `v2/generation.py` | Summary theo chapter rồi reduce; flashcard atomic batch; relation-grounded mindmap; MCQ blueprint/batch + retry chỉ câu reject; QA retrieval-grounded/abstain; chapter/topic scope | Fixture 5 pipelines, blueprint, MCQ regeneration, forged citation | Code chạy offline, chưa chứng minh chất lượng thực | Job orchestration, real document runs, gold labels; summary rất dài có thể vượt reduce budget và cần phân cấp thêm |
| 06 — Claim/evidence validation | `v2/quality.py` + evidence validator v1 | Kiểm tra ID/document/page/offset/quote; semantic judge structured supported/unsupported/uncertain; fail closed | Exact/paraphrase/unsupported/forged tests | Code xong, chưa calibrated | Cần human-reviewed gold set để đo false acceptance/rejection |
| 07 — Quality Gate/critic/revision | `v2/quality.py` | Hard gates, DQS 7 trọng số, threshold 0.85/0.95/0.90, critic, tối đa một revision, `public_artifact` chỉ serve accepted và giấu đáp án MCQ | Gate/revision/MCQ-view tests | Code xong, chưa đạt acceptance bằng số liệu | Chưa có gold human evaluation, chưa nối serving API |
| 08 — Gold/benchmark | `v2/evaluation.py` | Manifest nguồn/hash/split, hashed gold-file reference, saved prediction fingerprint, human rubric, P50/P95 và quality/unsupported metrics, CLI report; không bịa labels | `test_v2_evaluation.py` | Hạ tầng xong; benchmark thật chưa chạy | Thiếu 20–30 PDF được phép, gold annotation, human reviewers và nhiều method runs |
| 09 — Tests/handoff | `tests/test_v2_*`, `test_real_gemini.py`, `AI_PIPELINE_V2_HANDOFF.md` | Mock/offline, opt-in real smoke, integration contract và việc còn lại của Đại | Kết quả bên dưới | Đã bàn giao code; release chưa sẵn sàng | Platform E2E/load/chaos/security còn thiếu |

## File tạo/sửa

- Tạo: `ai_core/edumind_ai_core/v2/__init__.py`, `contracts.py`, `provider.py`, `retrieval.py`, `preparation.py`, `generation.py`, `quality.py`, `evaluation.py`.
- Tạo: `ai_core/tests/test_v2_pipeline.py`, `test_v2_evaluation.py`, `docs/ai/AI_PIPELINE_V2_HANDOFF.md`, báo cáo này.
- Sửa cộng thêm, không thay hành vi mặc định v1: `ai_core/edumind_ai_core/contracts/errors.py`, `ai_core/edumind_ai_core/providers/gemini.py`, `ai_core/tests/test_real_gemini.py`.

## Kết quả kiểm thử thực tế

| Phép thử | Lệnh/kết quả |
|---|---|
| AI Core offline sau thay đổi | `.\.venv\Scripts\python.exe -m pytest ai_core/tests -q` → **326 passed, 4 skipped** trong 13.99 giây; skip gồm BGE local và 3 smoke Gemini opt-in. |
| Backend hồi quy, chạy riêng | `.\.venv\Scripts\python.exe -m pytest backend/tests -q` → **83 passed**, 1 warning deprecation Starlette/httpx. |
| Gemini thật, nguồn synthetic | Nạp khóa cấu hình vào process, bật `EDUMIND_RUN_REAL_GEMINI=1`, chạy `ai_core/tests/test_real_gemini.py -q -p no:cacheprovider` → **2 passed** trong 4.32 giây (v1 extraction, v2 countTokens + structured QA). Chạy riêng `test_optional_real_v2_synthetic_summary_pipeline_smoke` → **1 passed** trong 9.74 giây (v2 extraction → summary → Quality Gate). Không gửi PDF riêng tư. |
| Gộp 2 thư mục trong một pytest invocation | Collection lỗi do `test_config.py`, `test_learning.py`, `test_retrieval.py` trùng module basename và import `test_learning` của backend; không coi đây là hồi quy v2. Chạy riêng từng bộ như trên. |

Các bài fixture kiểm tra contract/orchestration, **không** đo độ chính xác của model thật. Smoke thật chỉ có các đoạn tổng hợp ngắn; v2 end-to-end xác nhận pipeline chạy mà **không** khẳng định output đạt ngưỡng chất lượng hay latency production. BGE-M3 và local cross-encoder chưa chạy thực trên môi trường này.

## Benchmark và cổng phát hành

Chưa có bộ PDF/gold/human review được duyệt cho v2, nên **không có** số liệu thật về citation integrity 100%, unsupported claims <1%, human quality ≥85% đạt 4/5, QA P95 <12s, artifact P95 <30s hay 10 MCQ ~60s. `v2/evaluation.py` sẽ ghi các metric từ saved runs có nguồn và human review; nếu mẫu số bằng 0 sẽ trả `null`, không giả số 0% hoặc 100%.

Trước khi phát hành, Huy và Đại cần thực hiện blind evaluation tối thiểu 20–30 PDF đa dạng, 100 QA, 50 summary, 100 flashcard, 100 MCQ, 30 mindmap, có tiếng Việt/Anh và ca bảng/code/OCR/layout khó. So sánh v1, Lite, Flash, Flash+critic, dense và hybrid+rerank; lưu model/prompt/pipeline revision, source hash, latency và usage. Đại bổ sung load/chaos test để xác nhận P95, job durability, retry và lỗi UI. Threshold chỉ được chốt theo gold set và phân tích false pass/false reject.

## Việc Đại cần tích hợp

1. Review hợp đồng trong `AI_PIPELINE_V2_HANDOFF.md`; tạo migrations, PostgreSQL preparation repository và versioned artifacts/generation runs. Bảo đảm unique cache key và distributed idempotency để nhiều worker không extraction trùng.
2. SQL-scoped dense/FTS adapters với owner/document ACL, model revision và chỉ số phù hợp; pin và warm BGE-M3/reranker trong worker. Không dựa vào Python scope check làm ranh giới bảo mật.
3. Queue/worker, heartbeat/recovery, retry orchestration với tổng attempts/cost rõ ràng. Không giữ HTTP generation request 180–200 giây.
4. API v2/feature flag, AIErrorV2→HTTP/job mapping, accepted-only serving, MCQ answer protection, frontend progress/cancel/retry/resume, readiness và observability.
5. Backup, migration rehearsal, staged rollout/rollback; joint E2E/human review và sign-off trước khi bật v2.

## Definition of Done hiện tại

- **Đạt trong phạm vi AI Core:** code v2 có version, deterministic source validation, five fixture pipelines, quality decision/serving guard, evaluation runner và tests offline; smoke provider thật và v2 summary đầu-cuối bằng dữ liệu synthetic qua.
- **Chưa đạt cho Big Update production:** platform integration, durable jobs/ACL, local BGE/reranker validation, full real-PDF benchmark, human quality/unsupported claim targets, load P95 và rollback rehearsal. Vì vậy không tuyên bố hệ thống hiện đã nhanh/ổn định/chính xác theo mục tiêu phát hành.

Tham chiếu API Gemini: [countTokens](https://ai.google.dev/api/tokens), [generateContent/thinking](https://ai.google.dev/api/generate-content). Model profile mặc định là cấu hình khởi điểm và có thể thay đổi sau benchmark.
