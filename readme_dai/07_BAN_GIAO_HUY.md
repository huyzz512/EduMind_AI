# 07 · Bàn giao Phan Nhật Huy — Data & AI / Research Lead

[Mục lục](README.md) · Cập nhật tiếp nhận ngày **12/12/2026**.

Kết quả Huy bàn giao ngày 11/12/2026 tại commit `410761a`: [báo cáo AI và fixture](../docs/ai/HANDOVER_07_REVIEW.md), [đề xuất contract](../docs/ai/HANDOVER_07_CONTRACT_PROPOSAL.md), [kế hoạch benchmark](../docs/ai/HANDOVER_07_BENCHMARK_PLAN.md).

## Trạng thái tiếp nhận

| Phần việc | Kết quả / giới hạn |
| --- | --- |
| Runtime Core hiện hành + pack 07 | 395 Python tests pass, 3 real-model/API cases deselect; Đại không sửa `ai_core/` |
| Lỗi Mindmap Huy chỉ ra | Đã sửa dedupe theo node ID, giữ concept cùng nhãn khác nghĩa; BKT/cạnh/link luyện riêng; frontend test + browser 390px/1440px pass |
| PDF/source/quality adapters | 5 PDF Huy qua regression và live Next/API/PostgreSQL riêng; exact spans được đối chiếu, confidence thiếu giữ null, scan needs_ocr |
| Compact/evidence/BKT | Adapter tests Core pass; giữ gate và primary-concept policy; không biến SM-2 thành BKT |
| Human evaluation | Có adapter `HumanEvaluationRecord`, fingerprint/revision/owner guard và CLI `--content-review-bindings`; thiếu human labels giữ draft/uncertain |
| Sidecar mới trong proposal | **Chưa đưa runtime**: page-measurement, quiz-guidance, concept-bindings đều draft/design examples; Core hiện extra=forbid |
| OCR/hints/distractor/sense/benchmark | Chưa có engine/evaluator/sense registry/human gold đủ điều kiện; không thể gọi đây là tích hợp model production hoàn tất |

Probe JavaScript của Huy hiện 2 pass, 1 fail vì ca **KNOWN GAP** vẫn cố ý assert lỗi cũ chỉ còn một node Java. Sau sửa số node đúng là hai; Đại không sửa file thuộc Core. Frontend đã có acceptance test dùng fixture Huy. Chi tiết và lệnh ở [06 · Kiểm thử](06_KIEM_THU_VA_XU_LY_SU_CO.md).

## Prompt gửi Huy cho vòng tiếp theo

Sao chép phần dưới dấu phân cách. Phần web/DB/API/auth/deployment vẫn do Đại phụ trách.

---

Bạn là **Phan Nhật Huy — Data & AI / Research Lead của EduMind AI**. Đại đã tiếp nhận commit `410761a`, chạy 395 test Core offline, 5 PDF qua API/worker/DB thật và sửa lỗi Mindmap lọc mất concept cùng nhãn khác ID. Đọc `docs/ai/INTEGRATION_CONTRACT.md`, `HANDOVER_07_REVIEW.md`, `HANDOVER_07_CONTRACT_PROPOSAL.md`, `HANDOVER_07_BENCHMARK_PLAN.md` và `readme_dai/{03,04,06}*` trước khi làm.

Không cần làm lại bộ fixture đã bàn giao. Hãy xử lý chính xác các phần còn mở sau:

1. **Cập nhật characterization sau khi Đại sửa Mindmap.** Trong `ai_core/scripts/review_handover_07_ui.mjs`, ca `KNOWN GAP` hiện mong `nodes.length=1/omitted=1`. Chuyển thành acceptance: hai node khác ID cùng nhãn đều hiện, omitted=0, mastery 90%/20% không hoán đổi, giữ sourced edge và concept filter riêng. Chỉ sửa probe thuộc phạm vi của bạn; không sửa frontend để khôi phục lỗi cũ.
2. **Chốt đề xuất contract trước khi thêm runtime.** Ba sidecar hiện vẫn draft. Nộp version/type/nullability, producer–consumer, identity/fingerprint/revision, acceptance cases và phương án opt-in tương thích; phân biệt phần đã có code với design example. Không nhét field optional vào contract extra=forbid hoặc tự bật draft ở production.
3. **Đánh giá OCR/page/formula và guidance.** Chuẩn bị phương án engine/evaluator, nguồn gold/quyền sử dụng và tiêu chí kiểm chứng. Phân biệt engine confidence, character integrity, CER và formula accuracy. Hint/distractor cần evidence và semantic leakage/grounding review; private answer/rationale chỉ được xuất sau chấm. Chưa được đo thì trả null/not_evaluated/needs_review, không bịa số hoặc suy rationale từ chuỗi ở UI.
4. **Registry concept và provenance.** Handover đã xác nhận normalizer chưa có sense disambiguation. Đề xuất registry version, alias ambiguous/resolved và cách giữ IDs hiện hành qua preparation/re-extraction; không tự gộp BKT lịch sử theo nhãn. Giữ primary-concept policy; mapping unknown sau normalize/cross-page không được nâng exact nếu chưa đối chiếu raw.
5. **Human labels cho export đánh giá.** Backend đã có `content_reviews → HumanEvaluationRecord`, CLI `--content-review-bindings` và `content_human_evaluations.json`. Cung cấp gold IDs/crosswalk, rubric version, correctness/grounding, annotator reference và timestamp có timezone. Verified correction note không mặc nhiên chứng minh AI đúng. V1 artifact review không được gán sang QAReviewBundle V2 khác prediction; phải khớp fingerprint/revision. Chưa có human annotation thì giữ draft/uncertain.

**Ràng buộc:** Không tự đổi algorithm/provider/schema/threshold Quality Gate/DQS/BKT hoặc cấu hình phục vụ hiện tại. Những thay đổi AI mới ở trên cần đề xuất/đồng thuận trước khi implementation/rollout; chưa có cho phép thì không gọi paid inference/download model. Không sửa web, DB, API/auth/deployment của Đại. Chạy offline fixtures được phép trước.

**Đầu ra:** Bảng đã làm/chưa đo/phụ thuộc; path/fixture và expected result; lệnh test + kết quả thật; đề xuất release có version; danh sách chính xác dữ liệu/schema Huy bàn giao để Đại nối tiếp. Không báo hoàn thành OCR/human benchmark hoặc production AI khi chỉ có fixture/design examples.
