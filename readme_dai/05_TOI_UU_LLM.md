# 05 · Tối ưu ngữ cảnh và lượt gọi LLM

[Mục lục](README.md) · [Backend](03_BACKEND_VA_TICH_HOP_AI.md)

## 1. Cơ chế và ràng buộc

| Cơ chế | Triển khai | Điều không được suy diễn |
| --- | --- | --- |
| Context budget | `MAX_CONTEXT_TOKENS=3000`; dedupe, chọn nguyên chunk, giữ text/hash/offset | Không phải hạn mức tổng token thanh toán của job |
| Preparation reuse | Dùng KnowledgeUnit hợp lệ đúng nguồn/revision/model/prompt/index/chunking version | Không reuse unit stale hoặc tự sửa nguồn cho vừa budget |
| Prompt gọn | KnowledgeUnit làm ngữ cảnh chính, bỏ raw RAG metadata lặp; V2 chỉ gửi blueprint unit đang chờ | Không bỏ dữ liệu cần cho xác minh claim |
| Chunk alias V2 | Quiz/Flashcard trả `chunk_id` ngắn `c1`, `c2`…; backend khôi phục evidence trước parser/gate | ID có tồn tại không tự chứng minh entailment |
| Content cache | Hash chunk IDs + topic + artifact type, thêm identity yêu cầu/nguồn/model | Không reuse needs_review/rejected/partial hoặc khác owner/revision |
| Model routing | Fast model cho extraction/topic suggestions; model chính cho generation | Để trống fast model dùng model chính, không tự chọn model khác |
| Usage | Physical calls và application cache hits tách biệt | Ước tính chi phí không phải hóa đơn provider |

Nguồn thô không có cột “chunk accepted bởi Quality Gate”. Bootstrap kiểm tra contract/hash/provenance; generation dùng unit valid và evidence đã xác minh; học liệu đầu ra vẫn qua gate.

Budget dùng cận trên **byte UTF-8 của JSON ngữ cảnh**, bảo thủ hơn token BPE thực tế. Không thay tokenizer hay `token_count` trong schema Core. Instructions/schema/output và semantic review có chi phí riêng.
Không cắt giữa chunk. Không đủ ngữ cảnh trả `context_budget_exceeded`; thu hẹp topic/giảm yêu cầu thay vì đổi phạm vi âm thầm hoặc nới gate.

## 2. Cache và nguồn

V1 lưu `learning_artifacts.context_hash`; V2 dùng `ai_generation_runs_v2.context_hash`. Khóa lookup bao gồm query, variation, document/chunk hash, mode/model, version prompt/reviewer và budget. Chỉ reuse kết quả accepted, đủ số lượng, còn hợp lệ.

Cache V1 xác minh source references; V2 kiểm tra publication gate. V2 QA không dùng cache sinh học liệu này. Cache không thay ACL hoặc consent.
Backend dùng linking của Core để đối chiếu alias/chunk/evidence; ID lạ hoặc ngoài context bị từ chối. Semantic judge/revision vẫn nhận quote gốc. `quiz.py` chọn/chấm câu đã lưu nên không có lượt LLM cần tối ưu tại bước chấm.

## 3. Cấu hình và telemetry

| Biến | Tác dụng |
| --- | --- |
| `MAX_CONTEXT_TOKENS` | Budget mặc định 3000 theo bộ đo backend |
| `LLM_FAST_MODEL` | Extraction/preparation và `task_type=topic_suggestions`; rỗng dùng `LLM_MODEL` |
| `LLM_MODEL`, `LEARNING_LLM_MODEL` | Model chính/override generation hiện hữu |
| `REVIEW_LLM_MODEL` | Review V2 |
| `QUALITY_SEMANTIC_REVIEW_ENABLED` | Bật second pass được cấu hình, không bỏ consent/gate |
| `AI_USAGE_PRICES_USD_JSON` | Giá do operator cung cấp theo model ID/ngày hiệu lực; thiếu giá là chưa đo chi phí |

`ai_provider_calls` có `task_type`, `cache_hit`; Admin tách logical cache events khỏi physical calls/token/latency. Không tạo bảng usage thứ hai trùng nghĩa.

File chính: `backend/app/services/{context_budget,artifact_cache,compact_prompt,learning,v2_preparation,v2_generation,v2_qa,llm_provider,provider_usage,ai_usage_report}.py`; config tại `core/config.py`; migration **0013** được bao gồm khi `upgrade head`.

## 4. Cách đánh giá tối ưu

Dùng test [06](06_KIEM_THU_VA_XU_LY_SU_CO.md) và `backend/tests/test_token_optimization.py` để kiểm tra hard cap, dedupe, khôi phục evidence, model routing, cache isolation, không reuse partial/rejected và migration.
Để đo hiệu quả thực tế cần cùng corpus, model/version, số lượng học liệu và quality criteria; so sánh physical calls, provider tokens, cache hits và tỷ lệ accepted. Chưa có số đo phần trăm giảm chi phí/token trên tài liệu thật được xác nhận trong bộ tài liệu này.

Mặc định OpenAI hiện là `gpt-4o-mini` cho main/fast/learning/review theo yêu cầu. Mẫu `.env` điền tường minh cả bốn biến; bỏ override fast/learning thì chúng theo main. Key/model đã được thử thật; pipeline và các smoke ghi nhận tổng 44 lượt gọi/49.438 tokens trong vòng 12/12/2026. Đây là số đo của bộ thử, chưa phải đánh giá tiết kiệm chi phí trên corpus đối chứng. Cấu hình local đã pin snapshot thực trả về để giữ lineage. Lịch vòng đời model và cách đổi model: [02](02_CAI_DAT_VA_VAN_HANH.md).

## Đối chiếu transport và chi phí thật — 14/12/2026

Prompt compact phân biệt rõ alias nguồn `chunk_id=c1,c2` với `claim_id=claim_1,...`; mọi `item.claim_ids` phải tham chiếu claim đã khai báo và mọi claim phải được sử dụng. `BUDGET_VERSION=backend-context-v4-mcq-objectives` làm mất hiệu lực cache transport cũ; bản hiện hành thêm scope unit MCQ và reviewer identity. Các vòng trước dùng v2-claim-links và v3-distinct-flashcards. Không tự sửa ID, bỏ claim hay nới gate để hợp thức hóa đầu ra.

Trên PDF phép nhân, sửa prompt vẫn chưa làm batch 5 đạt chuẩn: Flashcard 0/5 accepted, MCQ lỗi liên kết claim. Tạo từng mục đã có Flashcard1/MCQ1 accepted. Artifact lỗi không được cache; chưa kiểm thử positive cache mới bằng inference thật ở revision này.

Summary/Mindmap V2 cần đầy đủ scope nhưng 8 KnowledgeUnit + evidence vượt cận byte bảo thủ của budget3000: trả `context_budget_exceeded`. **API/UI V2 hiện chưa có tùy chọn thu hẹp scope/topic**, nên không hướng dẫn người dùng chọn một nút chưa tồn tại. Thiết kế chia scope minh bạch/consent thuộc backlog Product của Đại, cần thống nhất contract với Huy; không âm thầm bỏ unit. File ngắn hơn là lựa chọn hiện có.

Đợt thật này chênh lệch Admin ghi 53 generation calls, 54.923 input + 14.702 output tokens đã đo, một call thiếu usage; đây là số đếm toàn đợt gồm retry/chẩn đoán, không phải chi phí một lần bấm hay benchmark tiết kiệm. Báo cáo JSON có ước tính chi phí phần đã đo, không thay hóa đơn. Không trừ hai percentile để gọi đó là latency của đợt mới.

### Giới hạn đã kiểm chứng ở bản điều phối MCQ

Dừng sớm giúp tránh lặp tốn phí, không chứng minh model sinh câu tốt hơn. Smoke scoped đầu nhận needs_review rồi gặp scope thiếu nguồn; lượt cuối trả provider_incomplete với 4096 output tokens, đúng cận output đang cấu hình, chưa có incomplete_details để xác định thêm. Không tự tăng output budget hay retry lỗi này. Model vẫn gpt-4o-mini-2024-07-18. Chi tiết tại `output/reports/MCQ_Efficiency_Fix_2026-12-14.json`; không diễn giải thành benchmark acceptance/cost giữa các model.
