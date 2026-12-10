# EduMind AI — Đại: tối ưu ngữ cảnh và lượt gọi LLM

> Vòng tiếp theo: [Data-Centric UX, heatmap và lịch sử góp ý](README_DATA_CENTRIC_UX.md), gồm migration 0014.

Ngày: 11/12/2026. Thay đổi trong adapter/backend, migration và phần hiển thị Admin.
Không sửa file, thuật toán, schema hoặc ngưỡng Quality Gate/BKT trong `ai_core/`.

## Đã triển khai

1. **Ngân sách ngữ cảnh:** `MAX_CONTEXT_TOKENS=3000`, loại chunk trùng nội dung, chọn
   nguyên chunk, giữ nguyên text/hash/offset. V1 lọc trước khi đóng lại `RAGContext`;
   V2 lọc knowledge unit hợp lệ và evidence đã đối chiếu nguồn, QA giới hạn cả retrieval.
   Giữ nguyên tokenizer/`token_count` của hợp đồng Core; không đổi sang bộ đếm khác trong schema.
2. **Ưu tiên preparation:** V1 tái sử dụng unit đã xác minh của đúng document/revision,
   extraction model, prompt, embedding và chunking version; không gọi extraction lần nữa.
   Prompt sinh nội dung dùng `KnowledgeUnit.content`, bỏ bản sao raw RAG passage và metadata lặp.
   V2 chỉ gửi unit của blueprint đang chờ, không gửi lại các unit đã xử lý khi retry một phần.
3. **Tham chiếu ngắn V2:** prompt Quiz/Flashcard dùng `chunk_id` alias `c1`, `c2`…;
   không gửi lại quote nguồn trong bước sinh này. Backend giữ ánh xạ tới chunk/evidence
   đã tải từ DB theo owner/revision và kiểm chứng bằng `edumind_ai_core.evidence.linking`.
   Response được khôi phục thành `evidence_ids` trước parser/Quality Gate Core.
   ID lạ, ngoài context hoặc sai nguồn bị từ chối. Nội dung claim vẫn cần thiết cho kiểm định.
   Semantic judge/revision vẫn nhận quote nguyên bản; không suy diễn chunk ID là bằng chứng đúng.
4. **Cache trước provider:** hash nền gồm danh sách chunk ID + topic + artifact type.
   Khóa lookup bổ sung document/hash chunk/revision, query, `variation_index`, mode/model,
   prompt/reviewer version và ngân sách để tránh tái sử dụng sai yêu cầu.
   V1 lưu `learning_artifacts.context_hash`; V2 dùng `ai_generation_runs_v2.context_hash`
   vì hai luồng có hợp đồng khác nhau. Chỉ kết quả accepted, đủ số lượng và còn hợp lệ mới reuse.
   V2 QA không dùng cache sinh học liệu này. Cache V1 kiểm tra lại source references;
   cache V2 kiểm tra lại publication gate. Không reuse `needs_review`/rejected/partial output.
5. **Routing:** `LLM_FAST_MODEL` cho `knowledge_extract`, preparation V2 và tác vụ
   `topic_suggestions`; để trống thì dùng `LLM_MODEL`. Sinh nội dung chuyên sâu giữ
   `LLM_MODEL`/override `LEARNING_LLM_MODEL` hiện hữu; review V2 giữ `REVIEW_LLM_MODEL`.
   API `POST /retrieval/answer` nhận thêm `task_type: "topic_suggestions"` để caller chọn
   đường nhanh một cách tường minh, vẫn yêu cầu consent và citation. Mặc định là `"qa"`.
   Endpoint gợi ý chủ đề từ metadata PDF không gọi LLM.
6. **Telemetry/Admin:** mở rộng bảng hiện hữu **`ai_provider_calls`** (module
   `provider_usage.py`) với `task_type`, `cache_hit`. Không tạo thêm sổ usage trùng lặp.
   Cache hit là sự kiện tái sử dụng ứng dụng, được tách khỏi physical calls, token, latency
   và ước tính chi phí provider. Admin có chỉ số cache và số lượt gọi theo tác vụ.

`quiz.py` chỉ chọn/chấm câu đã lưu và cập nhật BKT, không gọi LLM; không cần sửa thuật toán
ở đó. Tối ưu Quiz nằm trong luồng tạo câu dùng chung trước khi Quiz đọc pool accepted.

## Ràng buộc giữ nguyên

- Chunk thô **không có cột Quality Gate accepted**. Bootstrap extraction cần nguồn đã qua
  kiểm tra contract/hash/provenance. Bước generation chỉ dùng unit valid và evidence xác minh;
  học liệu vẫn phải vượt Quality Gate hiện hành trước khi được hiển thị/cache.
- Ngân sách dùng **cận trên byte UTF-8 của JSON ngữ cảnh**, bảo thủ hơn số token BPE thực tế,
  để có giới hạn cứng mà không tải tokenizer/model mới. Không dùng số này làm usage thanh toán.
  Instructions/schema/output và các lượt semantic review được đo riêng trong telemetry;
  `MAX_CONTEXT_TOKENS` không phải hạn mức tổng chi phí của một job.
- Không cắt giữa chunk hoặc viết lại source offsets để vừa budget. Nếu không đủ ngữ cảnh,
  trả lỗi `context_budget_exceeded`; giảm số câu/thẻ hoặc thu hẹp topic/chapter.
  Summary/mindmap không âm thầm biến bản toàn tài liệu thành bản chỉ phủ một phần.
- Không bỏ semantic review để tiết kiệm token, không đổi threshold, không tự tạo điểm accepted.
  Cache không thay thế consent/ACL và không gộp những `variation_index` khác nhau.
- Giữ retry/lease/idempotency của worker; không tự gửi PDF tới dịch vụ thật trong kiểm thử.

## File chính

| Nhóm | File |
| --- | --- |
| Budget/cache/prompt | `backend/app/services/{context_budget,artifact_cache,compact_prompt}.py` |
| Tích hợp | `services/{learning,v2_generation,v2_preparation,v2_qa,llm_provider}.py` |
| Usage/report | `services/{provider_usage,ai_usage_report}.py`, `db/models/provider_usage.py` |
| Cấu hình/API | `core/config.py`, `schemas/retrieval.py`, `api/v1/endpoints/retrieval.py`, `backend/.env.example` |
| Persistence | `db/models/{learning_artifact,ai_v2}.py`, `database/migrations/versions/0013_llm_context_cache.py` |
| Kiểm thử | `backend/tests/{test_token_optimization,test_worker_postgres}.py` |
| Admin/UI/triển khai | `frontend/components/admin-ai-usage.tsx`, `frontend/lib/{types,ai-errors}.ts`, `infra/docker/compose.full.yml` |

## Cấu hình và kiểm tra

```dotenv
# Dùng model được tài khoản/model gateway hỗ trợ; không tự chọn model thay bạn.
LLM_FAST_MODEL=""
MAX_CONTEXT_TOKENS=3000
```

Chạy migration **0013 trước khi đưa API/worker mới vào chạy**. Migration giữ dữ liệu cũ,
thêm cột nullable cho cache; các bản ghi cũ không trở thành cache hit hay được bịa usage.

```powershell
# Từ repo root; dùng virtualenv đã cài backend và DATABASE_URL của môi trường đích.
Push-Location backend
python -m alembic -c alembic.ini upgrade head
Pop-Location

# Kiểm thử DB riêng, không chạm DATABASE_URL đang chạy.
$env:EDUMIND_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp=tmp/pytest-token-local
Remove-Item Env:EDUMIND_TEST_POSTGRES_BIN
```

Không bật biến PostgreSQL thì 11 test PostgreSQL sẽ skip. Compose truyền cả hai biến mới
qua environment anchor chung cho API/worker; đã kiểm tra `config --quiet`, chưa rollout Docker.

Kiểm chứng: backend **210/210 pass** trên SQLite + PostgreSQL test riêng, không skip;
frontend **91/91 pass**, typecheck và production build pass. Các test mới bao phủ hard cap,
dedupe, giữ nguyên nguồn, wire schema/khôi phục evidence, ID ngoài context, routing, cache V1/V2,
không reuse review/rejected, cách ly owner/revision/model/query/variation và migration upgrade/downgrade.

Không gọi OpenAI/BGE trả phí trong vòng này. Chưa có số đo phần trăm giảm token/chi phí trên
tài liệu thật; kiểm thử xác nhận dữ liệu gửi ít hơn và cache hit không gọi lại provider.
