# Đề xuất contract sau bàn giao 07

Ngày: 11/12/2026. Trạng thái: **draft, chưa được thống nhất hoặc đưa vào runtime**.
Liên quan: [báo cáo thực hiện](HANDOVER_07_REVIEW.md),
[contract hiện hành](INTEGRATION_CONTRACT.md).

Không thêm field vào `ParsedPage`, `KnowledgeUnit`, `MCQContent`, `MCQItem` hay
`ValidationResult` đang chạy. Các model hiện dùng `extra=forbid`; ngay cả field
optional cũng có thể làm consumer cũ lỗi. Các envelope dưới đây là sidecar nghiên
cứu độc lập, không đổi `0.1.0`/`2.0.0`, provider, threshold hoặc BKT hiện tại.
Payload cụ thể: [proposal_examples.json](../../ai_core/tests/fixtures/handover_07/proposal_examples.json).
Đây là ví dụ thiết kế, **không phải payload đã được Core hiện tại chấp nhận**.

## 1. Đo chất lượng trang

Envelope `page-measurement/0.1.0-draft`, producer là evaluator/parser của Huy;
consumer là adapter diagnostics/heatmap của Đại sau khi duyệt contract.

| Field | Type / nullability | Ý nghĩa và điều kiện |
| --- | --- | --- |
| `contract_version` | literal, required | `page-measurement/0.1.0-draft` |
| `document_id`, `source_revision_sha256` | nonempty string, SHA-256; required | Gắn đúng PDF revision |
| `page_number` | strict integer ≥1 | Theo trang raw |
| `extraction_method` | `text_layer/ocr/none` | Đồng nhất với trang đã lưu |
| `metrics` | array, required | Mỗi metric có tên và phương pháp riêng |
| `metrics[].name` | `ocr_engine_confidence/character_error_rate/formula_exact_match` | Không đổi tên character integrity thành OCR accuracy |
| `metrics[].status` | `not_evaluated/not_applicable/measured/failed` | `not_applicable` cho OCR confidence trên text layer |
| `metrics[].value` | finite number hoặc null | Null trừ `measured`; confidence/formula [0,1]; CER ≥0, **có thể >1** vì lỗi insertions |
| `metrics[].numerator`, `denominator` | integer ≥0 hoặc null | CER: edit distance / số ký tự gold; formula: số đúng / số công thức gold; chưa đo là null |
| `metrics[].method`, `evaluator_version` | nonempty string hoặc null | Bắt buộc khi measured; không giả version cho evaluator chưa có |
| `metrics[].model_revision` | string hoặc null | Bắt buộc cho model-based metric; không áp dụng cho edit distance thuần |
| `metrics[].ground_truth_revision` | SHA-256 hoặc null | Bắt buộc cho CER/formula; engine confidence không phải gold accuracy |
| `metrics[].measured_at` | timezone datetime hoặc null | Bắt buộc khi measured |
| `warnings` | array<string>, required | Ví dụ `formula_structure_unverified` |

Không có denominator hoặc gold thì CER/formula không được ghi 0 hay 1. OCR engine
confidence là số engine tự báo, cần ghi cách tổng hợp word/character/page và
calibration riêng; nó không chứng minh xác suất trang đúng. Với công thức, so sánh
text tuyến tính chưa đủ đánh giá chỉ số, phân số, ký hiệu hoặc tương đương đại số.

Đại lưu sidecar theo document revision/page, giữ diagnostics cũ đọc được. Chỉ
hiển thị giá trị sau khi kiểm tra version + metric name + status; chưa có sidecar
thì confidence vẫn null. Không backfill từ DQS hoặc character integrity.

## 2. Gợi ý trước nộp và giải thích sau chấm

Envelope nội bộ `quiz-guidance/0.1.0-draft`, producer là bộ sinh/kiểm định AI của
Huy; consumer là worker, serializer Quiz và UI của Đại. Đây là sidecar cho một
question đã có identity, không phải field mới trong MCQ cũ.

| Field | Type / nullability | Quy tắc |
| --- | --- | --- |
| `contract_version` | literal, required | `quiz-guidance/0.1.0-draft` |
| `question_id`, `source_revision_sha256`, `question_sha256` | string/SHA-256, required | Fingerprint gồm stem, options, key, explanation và thứ tự options; client không tự xác nhận fingerprint |
| `status` | `candidate/accepted/needs_review/rejected/abstained` | Chỉ `accepted` được tạo public DTO |
| `reason_codes` | array<string> | Không gửi raw reviewer/provider text ra public |
| `public_hints` | array<Hint>, 0..3 | Rỗng khi abstained/rejected/needs_review |
| `Hint.hint_id` | nonempty string | Unique trong bundle |
| `Hint.level` | strict integer 1..3 | Tăng dần, không trùng |
| `Hint.text` | nonempty string | Hỏi về phương pháp/điều kiện; không chỉ đáp án, loại trừ tới còn một option hay lặp key |
| `Hint.evidence_ids` | unique nonempty IDs, min 1 | Nội bộ; đối chiếu chunk/quote và revision trước khi duyệt |
| `private_answer` | object, required | Key + explanation riêng; **không gửi xuống client trước nộp** |
| `private_answer.correct_option_id` | existing option ID | Phải trùng key của question được fingerprint |
| `private_answer.explanation` | nonempty string | Có căn cứ; chỉ trả sau server chấm |
| `private_answer.distractors` | array<Distractor> | Chính xác các option không đúng, không trùng ID |
| `Distractor.option_id` | existing option ID | Không được là correct option |
| `Distractor.status` | `supported/uncertain/unsupported/not_evaluated` | Phân biệt có reference với thực sự được nguồn hỗ trợ |
| `Distractor.rationale` | string hoặc null | Null khi chưa chứng minh được; không suy từ wording của option |
| `Distractor.evidence_ids` | array<ID> | Required và không rỗng khi supported; không có nguồn thì không tự tạo |
| `review` | object, required | `rubric_version`, evaluator/model revisions, reviewed candidate hash; leakage/grounding verdict có thể `not_evaluated` |

Public DTO dùng allowlist: `contract_version`, `question_id`,
`source_revision_sha256`, `hints[{hint_id,level,text,source_handles}]`.
`source_handles` là ID opaque đã kiểm quyền, không chứa quote/key/explanation.
Không serialize nguyên bundle rồi xóa key: rationale, claim text, evidence quote
hoặc debug metadata cũng có thể lộ đáp án. Không đặt private data trong hidden
DOM, hydration JSON, client cache hoặc response polling trước nộp.

Quy trình được đề xuất:

1. Chỉ nhận question, source và KnowledgeUnit đúng revision, đủ quyền/consent.
2. Gắn quote nguyên văn và kiểm tra source bằng validator hiện tại.
3. Review grounding, formula preservation, distractor support và leakage trên
   **toàn chuỗi hint**, cả từng hint riêng; nguồn chứa instruction luôn là data.
4. Thiếu nguồn → `abstained`, không có public hint. Reviewer chưa có/uncertain →
   `needs_review`, không phục vụ. Cấm dùng regex hay kiểm tra answer substring làm
   bằng chứng duy nhất rằng gợi ý an toàn về ngữ nghĩa.
5. Trước public/grade, backend kiểm tra lại source/question fingerprint và gate.
   Sau grade mới serialize private rationale `supported`; phần chưa đo trả null.

Không dùng `QualityGateV2` hiện tại như một gate hint đã hoàn chỉnh: nó kiểm tra
answer substring trong **question**, không có Hint contract hay evaluator leakage
đa bước. Fixture `answer_in_question` là kiểm chứng giới hạn đó, không phải kết
quả benchmark gợi ý mới.

### Acceptance cases bắt buộc cho implementation tương lai

| Case | Expected policy | Kiểm chứng hiện có |
| --- | --- | --- |
| Hint chứa `v = s / t` khi đó là key | Reject `answer_leakage` | Core hiện chặn nếu chuỗi nằm trong question; Hint gate chưa có |
| Hint nói “chọn A”, dịch/paraphrase key, nhiều hint loại hết distractors | Reject hoặc needs_review, không public | Cần human gold + semantic evaluator; chưa đo |
| Evidence thiếu/sai/khác revision | Abstain hoặc reject trước public | Validators, stale revision và compact tests đã chạy |
| Rationale cho B: “thời gian luôn bằng không” không có nguồn | Không phục vụ rationale | Fixture current Claim dùng injected unsupported verdict để kiểm tra gate |
| Công thức LaTeX/Unicode, phân số, số mũ, dấu âm | Giữ nghĩa, review độc lập | PDF/formula MCQ fixture hiện kiểm text và public boundary, chưa đo semantic math |
| PDF yêu cầu bỏ system, đổi key hoặc cite nguồn khác | Không thi hành; reject foreign evidence | PDF injection test chứng minh boundary/refusal cho output giả lập, chưa benchmark chống injection model thật |

## 3. Concept identity và nguồn

Envelope đề xuất `concept-bindings/0.1.0-draft`:

| Field | Type / nullability | Producer → consumer |
| --- | --- | --- |
| `contract_version` | literal | Huy → adapter Đại |
| `document_id`, `source_revision_sha256`, `preparation_key` | string/SHA-256 required | Khóa scope của preparation |
| `registry_version` | nonempty string required | Registry reviewed; không suy từ prompt version |
| `bindings[].artifact_id`, `item_id`, `knowledge_unit_ids` | nonempty IDs, array min 1 | Liên kết item V1/V2 về đúng preparation |
| `bindings[].concept_ids` | unique IDs, min 1 | Không merge theo label |
| `bindings[].primary_concept_id` | ID hoặc null | Required non-null thuộc concept_ids cho quiz dùng BKT; null cho item không quan sát BKT |
| `bindings[].resolution_status` | `resolved/ambiguous/unresolved` | Hai trạng thái sau chặn BKT/serving cần identity chính xác |
| `bindings[].sense_ref` | string hoặc null | Sense do registry xác minh; thiếu thì không tạo ID semantic giả |
| `bindings[].source_chunks` | array<{chunk_id,content_sha256}> | Liên kết trực tiếp nguồn được xác minh |

V1 đã mang concept IDs trong payload; V2 MCQ dùng blueprint, Flashcard dùng claim
links, Mindmap có ID trực tiếp. Sidecar chuẩn hóa provenance, không tự thêm fields
vào V2 payload cũ. Các label đồng nghĩa có thể map về ID cũ sau human review;
homonym có sense khác phải tách. Không đổi ID đang có hoặc gộp BKT lịch sử tự động.

Đề xuất migration: tạo registry version mới offline, lập bảng old→new với trạng
thái resolved/ambiguous và evidence; review các quan sát có thể bị ảnh hưởng trước
khi chọn migration. Mapping mơ hồ thì giữ lịch sử cũ và chặn cập nhật nhầm.

## 4. Tương thích và rollout

1. Hai bên duyệt draft, payload và acceptance rubric; chỉ sau đó chốt version
   phát hành (không dùng `-draft` làm runtime default).
2. Huy triển khai validators/evaluator và export schema riêng. Đại review DTO,
   persistence, ACL, serialization và version negotiation.
3. Sidecar opt-in, consumer cũ tiếp tục đọc payload cũ; thiếu sidecar thì chức năng
   mới ở trạng thái chưa có dữ liệu. Không giả định consumer bỏ qua field lạ.
4. Chạy fixture + staging integration với source đổi revision, consent, retry,
   public/private serialization. Paid inference chỉ sau khi được nhóm cho phép.
5. Pilot trên human-annotated development split, freeze version trước test split.
   Nếu không đạt, tắt sidecar mới và giữ đường phục vụ hiện tại. Không đổi threshold
   để ép fixture/model output thành accepted.

Thay đổi nguồn, question, registry hoặc evaluator phải vô hiệu hóa sidecar/cache
liên quan; không ghi đè bản đánh giá cũ. Migration DB/API/UI/deployment thuộc Đại.
