# 07 · Bàn giao Phan Nhật Huy — Data & AI / Research Lead

[Mục lục](README.md) · Cập nhật tiếp nhận ngày **12/12/2026**.

Kết quả Huy bàn giao ngày 11/12/2026 tại commit `410761a`: [báo cáo AI và fixture](../docs/ai/HANDOVER_07_REVIEW.md), [đề xuất contract](../docs/ai/HANDOVER_07_CONTRACT_PROPOSAL.md), [kế hoạch benchmark](../docs/ai/HANDOVER_07_BENCHMARK_PLAN.md).

## Trạng thái tiếp nhận

| Phần việc | Kết quả / giới hạn |
| --- | --- |
| Runtime Core hiện hành + pack 07 | 411 Python tests pass, gồm 3 case real API/model đã opt-in; provider/default model được vá theo yêu cầu mới, thuật toán/gate/BKT giữ nguyên |
| Lỗi Mindmap Huy chỉ ra | Đã sửa dedupe theo node ID, giữ concept cùng nhãn khác nghĩa; BKT/cạnh/link luyện riêng; frontend test + browser 390px/1440px pass |
| PDF/source/quality adapters | 5 PDF Huy qua regression và live Next/API/PostgreSQL riêng; exact spans được đối chiếu, confidence thiếu giữ null, scan needs_ocr |
| Compact/evidence/BKT | Adapter tests Core pass; giữ gate và primary-concept policy; không biến SM-2 thành BKT |
| Human evaluation | Có adapter `HumanEvaluationRecord`, fingerprint/revision/owner guard và CLI `--content-review-bindings`; thiếu human labels giữ draft/uncertain |
| Sidecar mới trong proposal | **Chưa đưa runtime**: page-measurement, quiz-guidance, concept-bindings đều draft/design examples; Core hiện extra=forbid |
| OCR/hints/distractor/sense/benchmark | Chưa có engine/evaluator/sense registry/human gold đủ điều kiện; không thể gọi đây là tích hợp model production hoàn tất |

Probe JavaScript của Huy đã chuyển ca KNOWN GAP thành acceptance đúng: hai node khác ID cùng nhãn đều hiện, omitted=0. Cả 3 probe pass; frontend cũng giữ acceptance bằng fixture Huy. Chi tiết và lệnh ở [06 · Kiểm thử](06_KIEM_THU_VA_XU_LY_SU_CO.md).

## Prompt gửi Huy cho vòng tiếp theo

Sao chép phần dưới dấu phân cách. Phần web/DB/API/auth/deployment vẫn do Đại phụ trách.

---

Bạn là **Phan Nhật Huy — Data & AI / Research Lead của EduMind AI**. Đại đã tiếp nhận commit `410761a`, chạy 411 test Core (gồm OpenAI/BGE thật đã được người dùng cho phép), 5 PDF qua API/worker/DB thật và sửa lỗi Mindmap lọc mất concept cùng nhãn khác ID. Đọc `docs/ai/INTEGRATION_CONTRACT.md`, `HANDOVER_07_REVIEW.md`, `HANDOVER_07_CONTRACT_PROPOSAL.md`, `HANDOVER_07_BENCHMARK_PLAN.md` và `readme_dai/{03,04,06}*` trước khi làm.

Không cần làm lại bộ fixture đã bàn giao. Hãy xử lý chính xác các phần còn mở sau:

1. **Kiểm chứng model/routing và chất lượng với cấu hình mới.** Theo yêu cầu mới, Đại đã vá provider chỉ gửi reasoning cho họ model hỗ trợ, mặc định main/fast/review là gpt-4o-mini, fallback embedding revision none/fixture khi không dùng BGE; không đổi thuật toán/gate/BKT. Core411/backend252/frontend108 pass; đã thử paid inference có giới hạn, xem phần bổ sung bên dưới. Cung cấp ma trận Structured Outputs, chi phí/latency/accepted rate trên corpus được phép và model tài khoản truy cập được. GPT-4o mini/4.1 mini có lịch ngừng 14/01/2027 theo OpenAI; đề xuất cấu hình kế nhiệm và test, không tự rollout hoặc gọi paid API. Probe dedupe Mindmap đã 3/3 pass, không cần sửa lại.
2. **Chốt đề xuất contract trước khi thêm runtime.** Ba sidecar hiện vẫn draft. Nộp version/type/nullability, producer–consumer, identity/fingerprint/revision, acceptance cases và phương án opt-in tương thích; phân biệt phần đã có code với design example. Không nhét field optional vào contract extra=forbid hoặc tự bật draft ở production.
3. **Đánh giá OCR/page/formula và guidance.** Chuẩn bị phương án engine/evaluator, nguồn gold/quyền sử dụng và tiêu chí kiểm chứng. Phân biệt engine confidence, character integrity, CER và formula accuracy. Hint/distractor cần evidence và semantic leakage/grounding review; private answer/rationale chỉ được xuất sau chấm. Chưa được đo thì trả null/not_evaluated/needs_review, không bịa số hoặc suy rationale từ chuỗi ở UI.
4. **Registry concept và provenance.** Handover đã xác nhận normalizer chưa có sense disambiguation. Đề xuất registry version, alias ambiguous/resolved và cách giữ IDs hiện hành qua preparation/re-extraction; không tự gộp BKT lịch sử theo nhãn. Giữ primary-concept policy; mapping unknown sau normalize/cross-page không được nâng exact nếu chưa đối chiếu raw.
5. **Human labels cho export đánh giá.** Backend đã có `content_reviews → HumanEvaluationRecord`, CLI `--content-review-bindings` và `content_human_evaluations.json`. Cung cấp gold IDs/crosswalk, rubric version, correctness/grounding, annotator reference và timestamp có timezone. Verified correction note không mặc nhiên chứng minh AI đúng. V1 artifact review không được gán sang QAReviewBundle V2 khác prediction; phải khớp fingerprint/revision. Chưa có human annotation thì giữ draft/uncertain.

**Ràng buộc:** Không tự đổi algorithm/provider/schema/threshold Quality Gate/DQS/BKT hoặc cấu hình phục vụ hiện tại. Những thay đổi AI mới ở trên cần đề xuất/đồng thuận trước khi implementation/rollout; chưa có cho phép thì không gọi paid inference/download model. Không sửa web, DB, API/auth/deployment của Đại. Chạy offline fixtures được phép trước.

**Đầu ra:** Bảng đã làm/chưa đo/phụ thuộc; path/fixture và expected result; lệnh test + kết quả thật; đề xuất release có version; danh sách chính xác dữ liệu/schema Huy bàn giao để Đại nối tiếp. Không báo hoàn thành OCR/human benchmark hoặc production AI khi chỉ có fixture/design examples.

## Bổ sung từ thử nghiệm OpenAI thật ngày 12/12/2026

Đã có xác thực OpenAI/Structured Outputs thật, preparation, Flashcard/Quiz accepted, chấm server và BKT idempotent; cache được kiểm tra bằng job thật. Không sửa thuật toán trong Core ở vòng này. PDF tự biên soạn có lớp chữ/Unicode/evidence: `output/pdf/EduMind_AI_Tai_lieu_test_CSDL.pdf`, bản cuối 2 trang, SHA256 `82ac17165b484f7ef8997966560d4f149a4f0af19ec4220dc12917ca78554a5b`.

Gửi Huy phần bổ sung sau cùng prompt chính:

> 1. **Lỗi tóm tắt nhiều chương có thể tái hiện bằng API thật.** Với PDF 2 trang trên, preparation có 3 unit valid/3 evidence, job summary trả `duplicate_claim_id` cả lần đầu và một lần retry. `ai_core/edumind_ai_core/v2/generation.py`, `_summary()` gom `draft.claims` của các chương rồi kiểm ID toàn cục (khoảng dòng 209-231), nhưng các lượt LLM độc lập có thể cùng tạo `c1`. Hãy xử lý namespace/cross-reference nhất quán tại producer, không bỏ kiểm uniqueness, không chỉ đổi field ID mà bỏ sót `ChapterSummary.claim_ids`. Thêm test hai chương cùng local claim ID, round-trip/reduce/source mapping và chống chồng ID. Bản 1 trang đã tạo summary accepted, nên không kết luận API OpenAI hỏng.
>
> 2. **Extraction chưa giữ quan hệ dạng structured cho Mindmap.** Tài liệu nêu rõ “Khóa ngoại tham chiếu Khóa chính”, gồm trang riêng mô tả chủ thể/đích/chiều quan hệ. Preparation vẫn chỉ trả 3 unit definition/fact, không có `unit_type=relation`; `_mindmap()` chặn `no_explicit_relations` đúng chính sách. Hãy đánh giá extraction prompt/normalization/contract của relation, đảm bảo subject/object là concept IDs canonical hợp lệ, có evidence thật và không suy diễn quan hệ từ co-occurrence. Thêm replay fixture cho PDF và acceptance từ preparation tới Mindmap, kèm tỷ lệ thành công trên corpus được phép. Không ép backend tự dựng cạnh hoặc đổi fact thành relation.
>
> 3. **Model alias và snapshot trong lineage.** OpenAI nhận `gpt-4o-mini`, trả metadata `gpt-4o-mini-2024-07-18`; `KnowledgeUnit.extraction_model` dùng resolved model trong khi `PreparationIdentity` dùng alias. Strict contract ném `Extraction lineage mismatch`. Đại đã khắc phục cấu hình local/Docker bằng pin snapshot thật, giữ nguyên guard và ghi nhận đúng telemetry. Huy đề xuất cách biểu diễn requested/resolved identity tương thích để alias không gây crash, không ghi giả model trong metadata hay nới lineage. Chưa thay schema khi chưa chốt contract.

Đầu ra cần có test offline tái hiện cả ba vấn đề và hướng dẫn paid smoke có giới hạn; không tự gọi thêm API hoặc thay đổi phục vụ mặc định. Response/debug cục bộ có thể chứa câu trả lời nên không đưa toàn bộ artifact riêng tư lên Git; chỉ chia sẻ fixture tự biên soạn được cho phép và metadata đã lọc.
