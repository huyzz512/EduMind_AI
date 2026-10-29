# EduMind AI — Kế hoạch Big Update: AI Pipeline v2

**Trạng thái:** Đề xuất triển khai  
**Đối tượng đọc chính:** Phạm Quốc Đại  
**Phối hợp AI Core:** Phan Nhật Huy  
**Phạm vi:** `ai_core/`, `backend/`, `database/`, `frontend/`, `infra/`, kiểm thử và tài liệu vận hành  
**Mục tiêu phát hành:** Một bản cập nhật đồng bộ, có thể rollback, thay thế luồng AI hiện tại sau khi đạt đủ cổng nghiệm thu

---

## 1. Mục đích tài liệu

Tài liệu này mô tả đầy đủ đợt nâng cấp lớn cho EduMind AI nhằm giải quyết bốn yêu cầu:

1. **Ổn định:** lỗi BGE/Gemini, mạng hoặc quota phải được nhận diện và phục hồi có kiểm soát; không trả lỗi chung chung hoặc làm mất tiến trình.
2. **Nhanh:** không giữ HTTP request trong 180–200 giây; không lặp lại extraction cho từng học liệu hoặc từng câu Quiz.
3. **Chính xác:** mọi luận điểm phải truy vết được về đúng tài liệu, trang và đoạn nguồn; không bịa citation.
4. **Chất lượng:** đầu ra phải có giá trị sư phạm, tự nhiên và bao quát; hệ thống thà từ chối tạo còn hơn trả sản phẩm kém chất lượng.

Đây là tài liệu phối hợp triển khai, không phải hướng dẫn ghi đè source hoặc `.env`. Mọi thay đổi database phải có migration và phương án rollback.

---

## 2. Hiện trạng và nguyên nhân gốc

### 2.1. Thời gian xử lý quá dài

Một lần tạo học liệu hiện thực hiện tuần tự:

```text
Retrieval
  → Gemini extraction
  → Gemini generation
  → Quality Gate
  → lưu database
```

Mỗi lượt Gemini có timeout 30 giây và tối đa 2 lần retry, tức tối đa 3 attempt. Hai lượt Gemini có thể chờ gần:

```text
2 bước × 3 attempt × 30 giây ≈ 180 giây
```

Log thực tế đã ghi nhận request tạo học liệu kéo dài khoảng 184–200 giây. Vì backend xử lý đồng bộ trong request, frontend có thể gặp timeout, socket reset hoặc hiển thị nhầm thành “không kết nối được FastAPI”.

### 2.2. Công việc AI bị lặp lại

- Extraction chạy lại cho mỗi summary, flashcard, mindmap hoặc MCQ.
- Quiz hiện sinh từng câu; mỗi câu lặp lại retrieval, extraction và generation.
- Knowledge đã trích xuất chưa được lưu như một lớp dữ liệu có version để tái sử dụng.

### 2.3. Ngữ cảnh bị giới hạn chưa hợp lý

Frontend hiện gửi cố định:

```text
top_k = 5
token_budget = 1024
```

`token_budget` đang dùng bộ đếm theo khoảng trắng, không phải token thực của Gemini. Với tài liệu dài, 5 đoạn và khoảng 1.024 từ không đủ để tạo tóm tắt hoặc mindmap có độ bao phủ tốt.

### 2.4. Đầu ra bị ép sao chép nguyên văn

Pipeline hiện yêu cầu factual output phải giống nguyên văn KnowledgeUnit/evidence vì Quality Gate chưa có semantic entailment judge. Hệ quả:

- Summary giống tập hợp câu trích hơn là bản tổng hợp.
- Flashcard dài dòng hoặc thiếu tính ghi nhớ.
- Mindmap có thể chỉ là danh sách nhãn rời rạc.
- MCQ có thể đúng nguồn nhưng câu hỏi và distractor kém tự nhiên.

### 2.5. Health check chưa phản ánh AI readiness

`/health` chỉ chứng minh FastAPI đang chạy. Nó không chứng minh:

- BGE-M3 đã load thành công.
- Vector index tương thích.
- Worker đang hoạt động.
- Gemini được cấu hình và gọi được.
- Circuit breaker có đang mở hay không.

### 2.6. Xử lý lỗi chưa thống nhất

Một số `AICoreError` chưa được map sang HTTP phù hợp, dẫn đến `500 Internal Server Error`. Frontend cũng đang gom nhiều lỗi mạng/CORS/provider thành một thông báo “Không kết nối được FastAPI”.

---

## 3. Mục tiêu nghiệm thu bắt buộc

| Nhóm | Mục tiêu phát hành |
|---|---|
| Availability | Không mất job khi reload frontend hoặc restart API |
| HTTP stability | Không còn request generation giữ kết nối 180–200 giây |
| Known errors | Timeout/quota/schema/provider error không được trả generic `500` |
| Citation integrity | 100% citation tồn tại, đúng document/chunk/page/offset |
| Unsupported claims | Dưới 1% trên gold evaluation set |
| Human quality | Ít nhất 85% đầu ra được chấm từ 4/5 trở lên |
| QA latency | P95 dưới 12 giây khi hệ thống đã warm |
| Single artifact | P95 dưới 30 giây ở background worker |
| Quiz batch | 10 câu hoàn tất mục tiêu trong khoảng 60 giây |
| Duplicate work | Một phiên bản tài liệu chỉ extraction một lần cho cùng pipeline version |
| Quality policy | Artifact không đạt gate không được phục vụ như nội dung hợp lệ |

Các con số trên là cổng phát hành, không phải lời đảm bảo cho mọi sự cố từ nhà cung cấp bên ngoài. Báo cáo nghiệm thu phải ghi môi trường, cấu hình model, kích thước tài liệu và percentile đo được.

---

## 4. Phân công trách nhiệm

### 4.1. Phan Nhật Huy — AI Core owner

Chịu trách nhiệm về tính đúng, khả năng truy vết và chất lượng đầu ra:

- Contract AI Pipeline v2.
- Token counting và model profiles theo tác vụ.
- Hybrid retrieval, reranking và context builder.
- Knowledge extraction có version.
- Pipeline riêng cho summary, flashcard, mindmap, MCQ và QA.
- Claim–evidence semantic validation.
- Quality Gate v2, critic và revision.
- Gold dataset, benchmark, human-evaluation protocol.
- Error taxonomy từ AI Core (`code`, `stage`, `retryable`).

### 4.2. Phạm Quốc Đại — Product/Platform owner

Chịu trách nhiệm về vận hành, tích hợp và trải nghiệm người dùng:

- Database schema và migrations.
- Persistence adapter cho KnowledgeUnit, evidence, job và generation run.
- Job queue, workers, idempotency và retry orchestration.
- API v2, access control, transaction và error mapping.
- Frontend progress/cancel/retry/resume.
- Same-origin proxy và session behavior.
- Docker Compose, Redis, health/readiness, metrics và logging.
- Load test, chaos test, backup, rollout và rollback.

### 4.3. Công việc chung

- Hai bên duyệt contract trước khi code tích hợp.
- Huy review mapping AI data; Đại review persistence/API/security.
- Hai bên cùng đánh giá output thật trên gold set.
- Chỉ phát hành khi cả chất lượng AI và độ ổn định nền tảng cùng đạt.

| Hạng mục | Chủ trì | Reviewer |
|---|---|---|
| AI v2 contracts | Huy | Đại |
| Model/token profiles | Huy | Đại |
| Retrieval/reranker | Huy | Đại |
| Knowledge extraction/generation | Huy | Đại |
| Quality Gate/benchmark | Huy | Đại |
| DB migrations/models | Đại | Huy |
| Queue/workers | Đại | Huy |
| API/error mapping | Đại | Huy |
| Frontend UX | Đại | Huy |
| Docker/observability | Đại | Huy |
| E2E/human evaluation/release | Cả hai | Cả hai |

---

## 5. Kiến trúc đích

```text
┌──────────────────────────────────────────────────────────────┐
│                         Next.js UI                           │
│  submit job · progress · cancel · resume · feedback          │
└──────────────────────────────┬───────────────────────────────┘
                               │ same-origin /api/v2
┌──────────────────────────────▼───────────────────────────────┐
│                         FastAPI API                           │
│ auth · ACL · validation · idempotency · job status           │
└───────────────┬───────────────────────────────┬──────────────┘
                │                               │
       ┌────────▼────────┐             ┌────────▼────────┐
       │ PostgreSQL      │             │ Redis broker    │
       │ pgvector        │             │ bounded queue   │
       │ source of truth │             └────────┬────────┘
       └────────┬────────┘                      │
                │                 ┌─────────────┴─────────────┐
                │                 │                           │
       ┌────────▼─────────┐  ┌────▼────────────────┐  ┌──────▼─────────────┐
       │ Document worker  │  │ Generation worker  │  │ Optional scheduler │
       │ parse/chunk      │  │ retrieval/rerank   │  │ cleanup/recovery   │
       │ embed/extract    │  │ generate/gate/save │  │ stale-job scan     │
       └──────────────────┘  └─────────────────────┘  └────────────────────┘
```

Nguyên tắc:

- FastAPI không giữ request chờ toàn bộ pipeline.
- PostgreSQL là nguồn trạng thái chính; Redis chỉ là broker/cache.
- Worker phải idempotent; chạy lại không tạo duplicate artifact hoặc tính phí vô hạn.
- Mọi dữ liệu AI lưu kèm model, prompt, contract và pipeline version.

---

## 6. Database và migrations — phần Đại triển khai

Tên bảng có thể điều chỉnh sau khi review convention hiện tại, nhưng phải cung cấp đủ dữ liệu sau.

### 6.1. `ai_jobs`

```text
id
owner_id
document_id
job_type
status                 queued/running/completed/failed/cancelled
current_stage
progress_percent
request_hash
pipeline_version
attempt_count
max_attempts
error_code
error_stage
error_retryable
safe_error_detail
created_at
started_at
heartbeat_at
finished_at
```

Ràng buộc:

- Mọi query phải scope theo `owner_id`.
- Có index cho `status`, `created_at`, `document_id`, `request_hash`.
- Có idempotency rule ngăn submit trùng cùng request đang chạy.
- Job mất heartbeat phải có cơ chế recovery, không tự động đánh completed.

### 6.2. `document_ai_states`

```text
document_id
document_hash
chunking_version
embedding_model
embedding_revision
extraction_model
extraction_prompt_version
pipeline_version
status
prepared_at
last_error_code
```

Mục đích: xác định tài liệu đã sẵn sàng cho pipeline nào và khi nào cần reindex/re-extract.

### 6.3. `knowledge_units`

Lưu contract KnowledgeUnit đã qua validation, bao gồm:

- `document_id`, `concept_id`, `unit_type`, `content`.
- Evidence/source chunk references.
- Model, prompt version, pipeline version.
- Validation status và warning codes.
- Stable content hash để chống duplicate.

### 6.4. `evidence_references`

Lưu:

- Document/chunk/page.
- Character offsets.
- Quote và quote hash.
- Claim/support status.
- Extraction/pipeline version.

Backend phải kiểm tra evidence thuộc đúng document của người dùng trước khi trả ra frontend.

### 6.5. `generation_runs`

```text
job_id
artifact_id
artifact_type
model
prompt_version
pipeline_version
input_tokens
output_tokens
latency_ms
attempts
provider_response_id
quality_score
validation_status
created_at
```

Không lưu API key, access token, chain-of-thought hoặc full provider error body.

### 6.6. Migration safety

- Chỉ migration tiến tới; không xóa bảng/cột cũ trong đợt đầu.
- Backup PostgreSQL và `backend/uploads` trước migration production.
- Artifact v1 vẫn đọc được.
- Artifact v2 có `pipeline_version` rõ ràng.
- Có script backfill/reindex chạy nền và resume được.

---

## 7. Job queue và worker — phần Đại triển khai

### 7.1. Thành phần đề xuất

- Redis làm broker và cache ngắn hạn.
- Celery hoặc Dramatiq làm worker framework; chọn một và ghi ADR.
- PostgreSQL lưu trạng thái authoritative.
- `document-worker` xử lý parse/chunk/embed/extract.
- `generation-worker` xử lý retrieval/generation/Quality Gate.

### 7.2. Yêu cầu worker

- BGE-M3 load một lần khi worker khởi động, không load trong request đầu tiên.
- Readiness chỉ chuyển sang ready sau khi model metadata được xác minh.
- Worker ghi heartbeat.
- Graceful shutdown: hoàn tất hoặc trả lại job an toàn.
- Concurrency có giới hạn để tránh nhân nhiều bản BGE trong RAM.
- Mỗi job có time budget và attempt budget.
- Retry chỉ khi AI error có `retryable=true`.
- Job lỗi vĩnh viễn chuyển sang failed/dead-letter, không retry vô hạn.

### 7.3. Idempotency

`request_hash` tối thiểu gồm:

```text
owner_id
document_id
artifact_type
normalized_topic
normalized_query
generation_options
pipeline_version
```

Nếu một request cùng hash đang queued/running thì trả lại `job_id` hiện tại. Nếu đã completed, API có thể trả artifact đã có trừ khi người dùng yêu cầu variation mới.

---

## 8. API v2 — phần Đại triển khai, Huy review contract

### 8.1. Endpoints đề xuất

```text
POST   /api/v2/documents/{document_id}/prepare-ai
POST   /api/v2/documents/{document_id}/learning-jobs
GET    /api/v2/ai-jobs/{job_id}
POST   /api/v2/ai-jobs/{job_id}/cancel
GET    /api/v2/documents/{document_id}/artifacts
POST   /api/v2/documents/{document_id}/questions
GET    /api/v2/health/live
GET    /api/v2/health/ready
GET    /api/v2/health/ai
```

### 8.2. Submit generation

Request:

```json
{
  "artifact_type": "summary",
  "scope": {
    "type": "topic",
    "topic": "Con trỏ trong C"
  },
  "query": "Giải thích khái niệm, cách khai báo và lỗi thường gặp",
  "difficulty": "intermediate",
  "length": "medium",
  "language": "vi",
  "count": 1,
  "allow_external_processing": true
}
```

Response:

```http
202 Accepted
```

```json
{
  "job_id": "...",
  "status": "queued",
  "current_stage": "queued",
  "progress_percent": 0
}
```

### 8.3. Job status

```json
{
  "job_id": "...",
  "status": "running",
  "current_stage": "quality_review",
  "progress_percent": 75,
  "attempt_count": 1,
  "artifact_id": null,
  "error": null
}
```

### 8.4. Error mapping

| AI/backend error | HTTP hoặc job result |
|---|---|
| Authentication/authorization | `401/403/404` |
| Invalid request/schema | `422` |
| Document chưa xử lý/index | `409` |
| Không đủ evidence | failed với `409` semantic result |
| Rate limit/quota tạm thời | `429`, có `Retry-After` |
| Provider timeout/unavailable | `503` |
| Provider output sai schema | `502` |
| Database/queue unavailable | `503` |
| Bug không dự kiến | `500`, có request/job ID |

`AICoreError` phải được map theo `stage`, `code`, `retryable`; không để rơi vào generic exception handler nếu là lỗi đã biết.

---

## 9. Provider reliability — Huy và Đại phối hợp

### 9.1. Phần Huy

- Provider config nhận model, timeout, thinking level, token budget và retry policy theo task.
- Provider trả metadata đầy đủ: latency, attempts, token usage, model, prompt version, response ID.
- Chuẩn hóa error codes cho authentication, permission, billing, rate limit, timeout, unavailable, invalid response, blocked và incomplete.

### 9.2. Phần Đại

- Backend/worker chọn đúng profile theo job type.
- Connect timeout và read timeout tách riêng.
- Circuit breaker theo model/provider.
- Global/user rate limiting.
- Không retry lỗi cấu hình, API key, schema hoặc permission.
- Theo dõi quota/cost và chặn submit mới khi hệ thống đã biết không thể phục vụ.

### 9.3. Retry policy đề xuất

```text
Interactive QA: tối đa 1 retry
Background generation: tối đa 2 retry
Retry: 408, 429, 500, 502, 503, 504, network timeout
No retry: 400, 401, 402, 403, 404 model, invalid schema, blocked
```

Retry phải dùng exponential backoff + jitter và tôn trọng `Retry-After`.

---

## 10. Retrieval v2 — Huy triển khai, Đại tích hợp pgvector

### 10.1. Luồng retrieval

```text
Dense BGE-M3 top 20
       +
PostgreSQL full-text/BM25 top 20
       ↓
Reciprocal Rank Fusion
       ↓
Cross-encoder reranker
       ↓
Diversity selection theo chapter/page
       ↓
Top 8–10 passages trong token budget thật
```

### 10.2. Yêu cầu

- ACL/document scope được áp dụng tại SQL trước khi dữ liệu rời backend.
- Có min-relevance threshold đã hiệu chỉnh.
- Không để 5 đoạn gần như giống nhau chiếm toàn bộ context.
- Có warning rõ khi context thiếu hoặc lệch chủ đề.
- Cache có version và tự invalidation khi embedding/reranker thay đổi.

### 10.3. Task-specific retrieval

- QA: query-focused hybrid retrieval.
- Summary toàn tài liệu: không dùng top-k đơn; dùng hierarchical chapter pipeline.
- Flashcard/Quiz: chọn concept có coverage, difficulty và diversity.
- Mindmap: ưu tiên KnowledgeUnit relation và concept graph.

---

## 11. Knowledge extraction và cache — Huy thiết kế, Đại lưu trữ

Extraction được chạy trong document preparation, không chạy lại cho mỗi artifact.

Cache key/version gồm:

```text
document_hash
chunking_version
embedding_revision
extraction_model
extraction_prompt_version
contract_version
```

Pipeline:

```text
PDF
 → immutable chunks
 → embeddings
 → batched knowledge extraction
 → deterministic evidence validation
 → persist KnowledgeUnit/EvidenceReference
 → document_ai_state = ready
```

Nếu pipeline version thay đổi, tạo version dữ liệu mới; không âm thầm dùng lẫn lineage cũ và mới.

---

## 12. Generation v2 — Huy triển khai

### 12.1. Tách source truth và nội dung hiển thị

Mỗi factual claim có evidence riêng, nhưng nội dung cho người dùng được phép diễn đạt tự nhiên:

```json
{
  "display_content": "Con trỏ lưu địa chỉ của một vùng nhớ.",
  "claims": [
    {
      "claim": "Con trỏ là biến lưu địa chỉ bộ nhớ.",
      "evidence_ids": ["ev-123"]
    }
  ]
}
```

Không tiếp tục dùng quy tắc bắt toàn bộ summary/back/explanation phải chép nguyên văn. Hard gate vẫn bắt evidence có thật; semantic gate đánh giá claim có được nguồn hỗ trợ hay không.

### 12.2. Tóm tắt

- Tóm tắt theo chapter/batch.
- Lập outline toàn tài liệu.
- Reduce thành bản tổng hợp cuối.
- Kiểm tra coverage và redundancy.
- Cho phép scope toàn tài liệu/chương/chủ đề.

### 12.3. Flashcard

- Sinh batch thay vì từng thẻ.
- Một thẻ, một learning objective.
- Front ngắn; back giải thích đủ dùng.
- Kiểm tra atomicity, duplication và difficulty.

### 12.4. Mindmap

- Dựa trên concept graph và explicit relation.
- Kiểm tra orphan node, duplicate edge, cycle bất thường và graph fragmentation.
- Không biến mindmap thành danh sách từ khóa không quan hệ.

### 12.5. MCQ

- Tạo blueprint trước: concept, difficulty, cognitive level.
- Sinh batch 5–10 câu.
- Kiểm tra đúng một đáp án, không lộ đáp án, distractor hợp lý.
- Chạy ambiguity/duplicate check.
- Chỉ sinh bổ sung phần bị loại, không chạy lại cả batch.

### 12.6. QA

- Hybrid retrieval + rerank.
- Mỗi claim có citation.
- Không đủ evidence thì abstain.
- Không dùng kiến thức ngoài tài liệu khi chế độ là document-grounded.

---

## 13. Token và model profiles — Huy đề xuất, benchmark quyết định

Không cho frontend/người dùng điều chỉnh token trực tiếp. UI chỉ chọn độ dài, độ khó, số lượng và scope; backend ánh xạ sang profile đã kiểm thử.

| Tác vụ | Context dự kiến | Output max dự kiến | Thinking |
|---|---:|---:|---|
| QA | 4k–6k | 2.048 | medium |
| Extraction batch | 6k–8k | 4.096 | minimal/low |
| Summary chapter | 8k–12k | 6.144 | medium |
| Flashcard batch | 6k–8k | 6.144 | medium |
| Mindmap | 6k–10k | 6.144 | medium |
| 10 MCQ | 8k–12k | 8.192 | medium |
| Critic/revision | candidate + evidence | 4.096 | low/medium |

Giá trị cuối cùng phải được chốt bằng benchmark về quality, latency và cost; không tăng token mù quáng.

Model profile khởi điểm để benchmark:

```text
Extraction: Gemini Flash-Lite
Generation: Gemini Flash
QA: Gemini Flash
Critic: Gemini Flash hoặc model mạnh hơn nếu benchmark chứng minh cần thiết
```

---

## 14. Quality Gate v2 — Huy triển khai, Đại phục vụ kết quả

### 14.1. Hard gates

- Contract/schema hợp lệ.
- Document ownership và source scope hợp lệ.
- Evidence ID tồn tại và không trỏ chéo tài liệu.
- Quote offsets/hash khớp immutable chunk.
- Không duplicate ID/content.
- MCQ có đúng một đáp án hợp lệ.
- Không trả đáp án MCQ trước khi submit Quiz.

### 14.2. Semantic/pedagogical scores

| Thành phần | Trọng số đề xuất |
|---|---:|
| Grounding/entailment | 30% |
| Correctness | 20% |
| Coverage | 15% |
| Clarity | 10% |
| Pedagogical usefulness | 10% |
| Relevance | 10% |
| Diversity/non-duplication | 5% |

Điều kiện accepted đề xuất:

```text
DQS >= 0.85
grounding >= 0.95
correctness >= 0.90
không có hard-gate failure
```

### 14.3. Revision loop

```text
Draft
 → deterministic validation
 → semantic/pedagogical critic
 → revision tối đa 1 lần nếu có thể sửa
 → đánh giá lại
 → accepted hoặc rejected
```

Không retry/revision vô hạn. Artifact rejected được lưu audit nhưng không hiển thị như nội dung học tập hợp lệ.

---

## 15. Frontend v2 — Đại triển khai

### 15.1. API connectivity

- Browser gọi same-origin `/api/v2`.
- Không hardcode `http://127.0.0.1:8000` trong public bundle.
- Next proxy đến backend nội bộ.
- Không trộn `localhost` và `127.0.0.1` khi dùng cookie.

### 15.2. Job UX

Hiển thị stage thực:

```text
Đang xếp hàng
Đang truy xuất nguồn
Đang tạo nội dung
Đang kiểm định bằng chứng
Đang tối ưu chất lượng
Hoàn tất
```

Yêu cầu:

- Reload trang vẫn khôi phục được job.
- Có cancel.
- Chặn double-submit.
- Hiển thị elapsed time, job ID và error code an toàn.
- Chỉ cho retry khi backend đánh dấu retryable.
- Cho phép tiếp tục dùng hệ thống trong khi job chạy.

### 15.3. Tùy chọn chất lượng

UI cho phép chọn:

- Scope: toàn tài liệu/chương/chủ đề.
- Độ khó: cơ bản/trung bình/nâng cao.
- Độ dài: ngắn/vừa/chi tiết.
- Số flashcard/câu Quiz.
- Ngôn ngữ.
- Mục tiêu: ghi nhớ/hiểu/vận dụng.

### 15.4. Feedback

Mỗi artifact có feedback có cấu trúc:

- Hữu ích/không hữu ích.
- Sai kiến thức.
- Không bám nguồn.
- Khó hiểu.
- Trùng lặp.
- Distractor/đáp án Quiz có vấn đề.

Feedback chỉ là dữ liệu đánh giá; không tự động thay đổi prompt hoặc huấn luyện model.

---

## 16. Health, observability và bảo mật — Đại triển khai

### 16.1. Health endpoints

`/health/live`: process API còn sống.  
`/health/ready`: DB, queue và dependency cần thiết sẵn sàng.  
`/health/ai`: trạng thái AI chi tiết.

Ví dụ:

```json
{
  "embedding": "ready",
  "embedding_device": "cpu",
  "embedding_revision": "...",
  "vector_store": "ready",
  "queue": "ready",
  "document_worker": "ready",
  "generation_worker": "ready",
  "llm_config": "ready",
  "circuit_breaker": "closed"
}
```

Read-only model metadata check không chứng minh inference/quota hoạt động. Staging/deployment cần một smoke generation nhỏ, có kiểm soát chi phí và không chứa PDF riêng tư.

### 16.2. Metrics

```text
job_queue_depth
job_duration_seconds
job_failure_total
retrieval_duration_ms
embedding_duration_ms
provider_duration_ms
quality_gate_duration_ms
provider_error_total
input_tokens
output_tokens
estimated_cost
accepted_rate
revision_rate
rejected_rate
```

### 16.3. Structured logs

Cho phép:

```text
timestamp
request_id
job_id
document_id
pipeline_version
stage
duration_ms
model
attempt
status
error_code
```

Không log:

- API keys, JWT, password.
- Toàn bộ PDF/chunk/prompt/provider response.
- Cookie/session token.
- Chain-of-thought.

### 16.4. Security

- Mọi read/write đều owner-scoped.
- Worker không tin `owner_id` từ payload không xác minh; job lấy ownership từ DB.
- Consent phải được lưu với generation request.
- Secret chỉ ở backend/secret store.
- Redis/PostgreSQL không public ra Internet.
- Artifacts và evidence của user khác không được xuất hiện trong cache key/result.

---

## 17. Docker/infra — Đại triển khai

Compose đích:

```text
postgres
redis
migrate
backend
document-worker
generation-worker
frontend
```

Yêu cầu:

- Healthcheck cho Redis, DB, API và workers.
- Backend chỉ ready sau migration.
- Worker mount model read-only.
- Persistent volumes cho PostgreSQL, uploads và Redis nếu cần durability.
- Resource limit hợp lý; tránh nhiều worker load nhiều bản BGE trên máy ít RAM.
- Có lệnh xem log riêng cho API và từng worker.
- Không dùng `down -v` trong hướng dẫn nâng cấp.

---

## 18. Kiểm thử và benchmark

### 18.1. Unit/contract tests

- AI contracts v2.
- Provider config/error mapping.
- Retrieval fusion/reranker/diversity.
- Evidence validation.
- Quality Gate từng artifact.
- Job state machine và idempotency.
- Ownership/ACL.
- Frontend API/job-state contracts.

### 18.2. Integration tests

- Upload → process → prepare AI → generate → accepted artifact.
- Worker crash/restart trong từng stage.
- Duplicate submit.
- Cancel job.
- Gemini timeout/429/503/invalid JSON.
- BGE unavailable.
- Redis/DB outage.
- User A không đọc job/artifact của user B.

### 18.3. Load tests

- Nhiều user đọc tài liệu trong khi generation chạy.
- Queue có nhiều job nhưng API vẫn phản hồi nhanh.
- Worker concurrency không vượt RAM/CPU budget.
- Đo P50/P95/P99 và error rate.

### 18.4. Gold evaluation set — Huy chủ trì

Tối thiểu:

- 20–30 PDF đa dạng.
- 100 QA có đáp án/citation.
- 50 summary.
- 100 flashcard.
- 100 MCQ.
- 30 mindmap.
- Tiếng Việt và tiếng Anh.
- PDF có bảng, code, OCR kém và bố cục phức tạp.

So sánh:

- Pipeline v1 hiện tại.
- Flash-Lite generation.
- Flash generation.
- Flash + critic/revision.
- Dense retrieval và hybrid + reranker.

### 18.5. Human review

Mỗi mẫu chấm 1–5 cho:

- Correctness.
- Grounding.
- Coverage.
- Clarity.
- Pedagogical usefulness.
- Non-duplication.

MCQ chấm thêm ambiguity và distractor quality; mindmap chấm coherence và relationship quality.

---

## 19. Lộ trình triển khai đề xuất

### Tuần 1 — Contract và platform skeleton

**Huy**

- Chốt contracts v2 và error taxonomy.
- Tạo baseline benchmark v1.
- Tách task/model/token profiles.

**Đại**

- Migration cho jobs, AI state, knowledge, evidence và generation runs.
- Redis/worker skeleton.
- Job status API.
- Sửa same-origin frontend API.

**Cổng:** job giả lập đi qua queue, lưu trạng thái và recovery sau restart.

### Tuần 2 — Retrieval và knowledge cache

**Huy**

- Hybrid retrieval, reranker và token counting thật.
- Extraction v2 có version.

**Đại**

- Pgvector/full-text adapters.
- Knowledge/evidence persistence.
- AI preparation job và readiness.
- Preload BGE trong worker.

**Cổng:** một tài liệu chỉ extraction một lần trên cùng pipeline version.

### Tuần 3 — Generation và Quality Gate v2

**Huy**

- Pipeline riêng cho từng artifact.
- Batch Flashcard/MCQ.
- Semantic gate, critic và revision.

**Đại**

- Generation orchestration.
- Error mapping, idempotency và circuit breaker.
- Artifact v2 serving.

**Cổng:** rejected/needs-review artifact không bị phục vụ như accepted content.

### Tuần 4 — Frontend và observability

**Đại**

- Progress/cancel/resume/retry UI.
- Metrics, dashboards và structured logs.
- Worker/container hardening.

**Huy**

- Prompt/model tuning từ benchmark.
- Chuẩn hóa quality/error reason codes cho UI.

**Cổng:** reload không mất job; mọi lỗi đã biết có stage/code đúng.

### Tuần 5 — Staging và release

**Cả hai**

- Chạy full test, benchmark, human review và load test.
- Backup và migration rehearsal.
- Reindex/extract v2 ở background.
- Canary/shadow comparison v1-v2.
- Ký nghiệm thu và chuyển default khi đạt toàn bộ tiêu chí.

Ước lượng: khoảng 5 tuần tập trung cho hai người; 7–8 tuần nếu làm bán thời gian.

---

## 20. Chiến lược phát hành và rollback

Feature flags:

```env
AI_PIPELINE_VERSION=v2
AI_V2_ENABLED=true
AI_V2_DEFAULT=false
```

Quy trình:

1. Backup PostgreSQL và uploads.
2. Chạy migration additive.
3. Deploy Redis/workers/API nhưng chưa bật v2 mặc định.
4. Chuẩn bị AI state v2 cho nhóm tài liệu thử nghiệm.
5. Chạy shadow/canary, so sánh benchmark và metrics.
6. Bật v2 cho nhóm nhỏ.
7. Đạt cổng nghiệm thu mới bật `AI_V2_DEFAULT=true`.
8. Giữ pipeline v1 đọc được trong một chu kỳ release.

Rollback:

- Tắt feature flag v2.
- Dừng nhận job v2 mới, cho phép job đang chạy kết thúc hoặc cancel an toàn.
- Frontend/API quay lại đọc artifact v1.
- Không rollback migration bằng thao tác phá dữ liệu trong tình huống khẩn cấp.

---

## 21. Definition of Done

Big Update chỉ hoàn thành khi có đủ:

- [ ] AI contracts v2 được Huy và Đại duyệt.
- [ ] Migration và rollback guide được kiểm thử trên bản sao dữ liệu.
- [ ] Queue/workers hoạt động và recovery sau restart.
- [ ] BGE preload/readiness đúng.
- [ ] Same-origin frontend API, không hardcode backend loopback URL.
- [ ] Knowledge extraction được cache/version hóa.
- [ ] Retrieval v2 và task-specific generation hoạt động.
- [ ] Quality Gate v2 + bounded revision hoạt động.
- [ ] Không known provider error nào trả generic `500`.
- [ ] Không artifact rejected/needs-review nào hiển thị như accepted.
- [ ] Citation mở đúng document/page/chunk.
- [ ] Unit, contract, integration và E2E tests pass.
- [ ] Benchmark report trước/sau hoàn tất.
- [ ] Human evaluation đạt ngưỡng.
- [ ] P50/P95 latency và error-rate report đạt mục tiêu.
- [ ] Token/cost report được review.
- [ ] Load/chaos tests đạt.
- [ ] Backup, migration rehearsal, canary và rollback rehearsal hoàn tất.
- [ ] Huy ký nghiệm thu chất lượng AI.
- [ ] Đại ký nghiệm thu backend/frontend/infra.

---

## 22. Việc Đại nên thực hiện đầu tiên

Trước khi bắt đầu sửa frontend hoặc tăng timeout thêm, Đại nên làm theo thứ tự:

1. Review tài liệu này cùng Huy và chốt contract/job state/error taxonomy.
2. Tạo nhánh triển khai cho Pipeline v2; không ghi đè `.env`, DB hoặc uploads.
3. Thiết kế migrations additive cho `ai_jobs`, `document_ai_states`, `knowledge_units`, `evidence_references`, `generation_runs`.
4. Dựng Redis và worker skeleton, chứng minh job recovery/idempotency.
5. Chuyển frontend sang same-origin API.
6. Thêm `/health/live`, `/health/ready`, `/health/ai`.
7. Chỉ sau khi platform skeleton ổn định mới nối retrieval/extraction/generation v2 của Huy.

Không nên tiếp tục giải quyết vấn đề bằng cách tăng proxy timeout. Timeout dài chỉ che giấu việc pipeline đồng bộ và không làm chất lượng đầu ra tốt hơn.

