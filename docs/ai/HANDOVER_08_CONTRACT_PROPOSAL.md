# Sidecars, concept registry và annotation bindings

**DRAFT / PROPOSED**, chưa có production validators/serializers/evaluators cho các
contract mới. Bản này bổ sung identity/revision rõ ràng cho proposal H07; không đổi
strict schemas `0.1.0`/`2.0.0` đang chạy. Không tự thêm optional field.

## Phân loại deliverable

| Thành phần | Mức triển khai |
| --- | --- |
| ParsedPage, KnowledgeUnit, V1/V2 payload, EvidenceReference | Existing implementation; offline suite hiện hành |
| content_review → HumanEvaluationRecord, V2 quiz concept binding | Existing adapter; H08 có test read-only adapter, không phải DB end-to-end mới |
| sidecars.schema.json bên dưới | Draft schema, chưa đăng ký runtime, chưa xác minh bằng provider/JSON Schema validator đầy đủ |
| identity_design_cases/research_cases | Design examples; test-vector checking không phải semantic evaluator |
| Summary diff | Proposed implementation đã chạy trong module test cô lập, chưa áp dụng |
| Page metric, guidance, registry V1 mới | Chưa production-ready; cần Huy/Đại phê duyệt, implementation và human evaluation |

Định nghĩa field máy đọc: [sidecars.schema.json](proposals/handover_08/sidecars.schema.json),
JSON Schema draft 2020-12, `additionalProperties=false` trên mọi object. Tất cả
property khai báo là **required trên wire**; không có field optional được bỏ qua.
Nullable chỉ các property có nhánh `null`. Chưa biết một value dùng null và status
thích hợp, không omit tùy ý. IDs là nonblank opaque strings; số đếm là integer
không nhận bool; số đo finite. Date-time bắt buộc timezone và kiểm tra format bằng
validator có format assertion. Schema chỉ structural; semantic rules dưới đây bắt
buộc khi triển khai và không được coi là đã thực thi bởi file schema.

## Binding dùng chung

`binding`: document_id, source_revision_sha256, artifact_id, artifact_fingerprint,
artifact_revision, preparation_key(nullable SHA256), producer_version, created_at.
`artifact_fingerprint` SHA256 của canonical UTF-8 JSON, sorted keys, separators `,`/`:`,
không normalize nội dung, không sort semantic arrays (options/claims/chapters).
Lưu `fingerprint_algorithm=canonical-json-v1` trong version specification; đổi thuật
toán cần version mới. Với V1 reviews tiếp tục dùng chính `fingerprint(candidate)`
và `content_review.revision()` hiện có, không thay bằng thuật toán giống tên.

Artifact revision là identity nội dung/source/config được lưu bất biến; không phải
version ghi chú `v1.1`. Timestamp không thay thế revision. preparation_key phải
nonnull ở guidance/concept bindings; page evaluator độc lập có thể null. Sidecar ID
đề nghị `hash(contract_version + binding + canonical sidecar body)`; storage index
theo document owner scope + source revision + artifact revision + version. Không
đưa owner PII vào prompt/public sidecar. Auth scope là trách nhiệm consumer.

## Page measurement — page-measurement/0.2.0-draft

Mục đích: lưu phép đo cụ thể từng trang, không ép confidence vào ParsedPage.
Producer: Huy parser/OCR/evaluator offline; consumer: Đại diagnostics/heatmap sau duyệt.

| Field | Type/nullability | Meaning |
| --- | --- | --- |
| binding | object, required | artifact_id trỏ page extraction artifact; fingerprint gồm source/page/raw text/parser config |
| page_number | integer ≥1 | one-based |
| extraction_method | text_layer/ocr/none | phương pháp thực dùng |
| raw_text_sha256, parser_revision | SHA256, nonblank | text bất biến và extractor version |
| metrics | array<Metric> | rỗng hợp lệ khi chưa có phép đo |
| warnings | unique IDs | safe reason codes |
| Metric.name | enum trong schema | OCR confidence, integrity, CER, formula exact/semantic, text layer integrity tách biệt |
| status | measured/not_evaluated/not_applicable/failed | phân biệt không đo, không áp dụng và lỗi |
| value | finite number ≥0 hoặc null | ≤1 cho các fraction/confidence; CER có thể >1 |
| numerator, denominator | integer ≥0 hoặc null | đo tỷ lệ cần denominator >0 và value khớp tỷ lệ |
| method, evaluator_version | string hoặc null | nonnull khi measured |
| model_revision | string hoặc null | nonnull nếu evaluator dùng model/engine; không giả revision cho edit distance |
| ground_truth_revision | SHA256 hoặc null | nonnull cho CER/formula accuracy |
| measured_at | timezone datetime hoặc null | nonnull khi measured |
| aggregation | string hoặc null | mô tả word/char/page aggregation của engine confidence |
| reason | string hoặc null | nonnull khi không measured |

Lifecycle: extraction→candidate measurements→validate→append immutable record;
source/text/parser/gold/evaluator đổi tạo revision mới, record cũ stale. Không có
sidecar thì confidence null, scan giữ needs_ocr. Text-layer confidence là
not_applicable. Không suy CER từ engine confidence/character integrity/DQS.
Acceptance: insertions làm CER>1 hợp lệ; gold rỗng/mất → null; fake 100% khi chưa
đo, bool/NaN, foreign page/hash, unknown metric hoặc reused evaluator revision → reject.
Giá trị character integrity cao không authorize text-layer extraction về ngữ nghĩa.

## Quiz guidance — quiz-guidance/0.2.0-draft

Producer: Huy generator + evidence/semantic/pedagogy/leakage reviewers. Consumer:
Đại private worker store, Quiz server serializer và UI DTO sau duyệt. Parent
question phải đúng artifact/source/preparation revision. question_sha256 gồm stem,
ordered option IDs/text, private key, explanation. Hash được server tính, không tin client.

| Field | Type/nullability | Rule |
| --- | --- | --- |
| question_id, question_sha256 | ID, SHA256 | binding đúng câu và option order |
| status | candidate/accepted/needs_review/rejected/abstained/stale | accepted là policy decision, schema hợp lệ chưa đủ |
| reason_codes | unique IDs | safe, không raw provider messages |
| public_hints | array 0..3 | chỉ accepted có thể nonempty; name này không cho phép serialize cả bundle |
| Hint | id, level integer1..3, text, evidence_ids min1 | id/level unique, level tăng; evidence refs nội bộ |
| private_answer | object | correct_option_id, explanation, distractors[]; nonnull nội bộ |
| Distractor | option_id, status, rationale nullable, evidence_ids | exactly incorrect options; supported cần rationale+source, còn lại null rationale |
| review | object | rubric_version, evaluator_version nullable, model_execution_fingerprint nullable, reviewed_candidate_sha256, grounding/correctness/pedagogy/leakage verdicts, human_evaluation_status, reviewed_at nullable |

Verdicts `pass/fail/uncertain/not_evaluated`; leakage=pass nghĩa không phát hiện
rò rỉ theo rubric đã đánh giá, không phải bảo đảm tuyệt đối. Thiếu evaluator hoặc
human pilot chưa đủ → needs_review. Khi accepted, cả review và candidate hash phải
khớp, không có verdict uncertain/not_evaluated. Điểm/key chưa được chấm hoặc user
không có quyền → không trả private bundle. Mỗi distractor có rationale riêng;
không suy rationale từ câu UI hay từ việc option khác key.

Lifecycle: private candidate→source validation→single+combined hint review→human
pilot→accepted→authorized pre-submit DTO; submission được server grade→post-submit
DTO. Sửa stem/options/key/source/rubric/model tạo revision mới và invalidate sidecar.
No evidence → abstained; stale→withheld; duplicate hints/leakage→reject/review.

Public DTO đề nghị `quiz-hints-public/0.1.0-draft`: chỉ contract_version,
question_id, opaque source_revision_handle và hints[{hint_id,level,text,source_handles[]}].
Source handles phải kiểm ACL và leakage; không quote, private fingerprint, key,
correctness flags, claim text, rationale, debugging hay option-specific reason.
Post-submit DTO `quiz-feedback-private/0.1.0-draft` chỉ tạo sau persisted server
grading + owner/session/submission/revision guard; ghi điểm chấm, key, supported
rationales. Không hidden DOM/hydration/client cache chứa private answer trước submit.
Đây là DTO design, serializer chưa triển khai.

Acceptance: missing/foreign evidence, stale question, modified option order,
incorrect distractor ID, hint paraphrase đáp án, đáp án qua chuỗi hint, private data
trong polling/SSR, ungraded session hoặc khác owner → reject/withhold. Hint trung
tính có evidence + rubric được duyệt mới được phục vụ; frontend 3 câu dẫn tĩnh
không trở thành evaluated AI guidance. [Research rubric](HANDOVER_08_RESEARCH_PLAN.md).

## Concept bindings — concept-bindings/0.2.0-draft

Producer: Huy registry resolver trên valid preparation; consumer: Đại learning,
quiz/BKT adapters. V1 concept IDs vẫn nằm payload; V2 blueprint/claim links vẫn theo
implementation hiện có. Sidecar không làm mất source-of-truth hiện hành.

| Field | Type/nullability | Rule |
| --- | --- | --- |
| registry_version, normalizer_version | strings required | phiên bản có thể tái lập |
| bindings | array<ConceptBinding> | item IDs unique trong artifact |
| item_id | ID | tồn tại trong artifact bound |
| knowledge_unit_ids | unique IDs min1 | đúng preparation |
| concept_ids | unique IDs | resolved phải min1; unresolved có thể [] |
| primary_concept_id | ID hoặc null | quiz/BKT resolved: phải nonnull, thuộc concept_ids; artifact không quan sát BKT có thể null |
| resolution_status | resolved/ambiguous/unresolved | ambiguous/unresolved không phát BKT event dựa trên mapping mới |
| sense_ref | string hoặc null | resolved cần registry sense đã review |
| source_chunks | array min1 | chunk_id, content_sha256, mapping_status exact/unknown, evidence_ids min1 |

Unknown sau normalization/cross-page không tự nâng exact. Exact đòi raw page
substring/hash/offset đối chiếu; source_chunks chỉ trỏ EvidenceReference có span,
không tạo offset từ label. Consumer kiểm item→unit→concept→evidence/source cùng
revision; không coi structural validity là semantic resolution.

Lifecycle: unresolved candidate→evidence review→resolved binding→frozen revision;
registry/source/artifact đổi thì regenerate binding, không sửa lịch sử. Chấp nhận
hai concept cùng nhãn khác sense/ID; từ chối label merge, unknown IDs, ambiguous
alias được gán primary, stale chunks hoặc cross-owner preparation.

## Concept registry — concept-registry/0.1.0-draft

Định nghĩa schema thiết kế (chưa có runtime model): root required contract_version,
registry_id, registry_version, namespace, entries[], crosswalk[], created_at(timezone),
review_status=draft/reviewed. Mọi object extra=forbid, các trường sau required:

| Object | Fields và types |
| --- | --- |
| Entry | concept_id ID, label string, sense_id ID, sense_definition string, aliases[] string, status active/deprecated/unresolved, evidence_bindings[] EvidenceBinding, revision ID, previous_revision ID/null |
| EvidenceBinding | document_id ID, source_sha256 SHA256, chunk_id ID, quote_sha256 SHA256, evidence_id ID, raw_mapping_status exact/unknown, resolution resolved/ambiguous/unresolved |
| AliasResolution | alias string, candidate_concept_ids[] unique ID, resolved_concept_id ID/null, sense_context string/null, evidence_bindings[], reviewer_ref ID/null, reviewed_at timezone/null |
| Crosswalk | old_registry_version ID, old_concept_id ID, new_registry_version ID, new_concept_ids[] ID, relation same/split/merge/unresolved, status proposed/reviewed/rejected, evidence_bindings[], reviewer_ref ID/null, reviewed_at timezone/null |

Entry.aliases chỉ các tên đã resolve đúng sense. Ambiguous aliases lưu riêng bằng
AliasResolution (root thêm required `alias_resolutions[]`), không auto chọn một
candidate. ID mint từ registry namespace+immutable sense identity, không hash
label làm sense. Rename giữ ID; cùng nghĩa qua re-extraction giữ ID nếu evidence
mapping đã xác minh. Không có sense đủ evidence → unresolved, không mint "exact".
Registry version hash canonical snapshot; revision history append-only.

Tác động: KnowledgeUnit giữ concept+relation ends; Flashcard/MCQ nối blueprint/
claim→unit; Summary không merge claim theo label; Mindmap node/edge nối đúng ID;
evidence offsets giữ nguyên; artifact revision đổi khi binding đổi. BKT state và
history tiếp tục keyed learner+canonical concept ID. Một crosswalk split/merge
không authorize merge mastery/history. Chỉ same-sense one-to-one đã duyệt mới có
thể đề nghị migration riêng; mặc định giữ historical ID. Primary-only và thuật toán
BKT giữ nguyên; SM-2 không trở thành observation. Tests H08 chứng minh isolation
trên simulation, không phải concurrency/database hoặc calibration thực tế.

## Backward compatibility, opt-in và migration

| Producer / consumer | Kết quả |
| --- | --- |
| V1/V2 hiện hành → consumer hiện hành | không đổi |
| Thêm sidecar fields vào strict payload cũ | bị từ chối; cấm làm |
| Sidecar draft → production consumer hiện tại | unsupported version, không bật tính năng |
| Không có sidecar → consumer tương lai opt-in | missing/not_evaluated; không backfill bằng guessed scores |
| Sidecar đã duyệt + exact version + đúng fingerprints | đọc theo schema/semantic guards đã triển khai |
| Sai version/source/revision/owner | reject; không silently strip fields |

Đề nghị capability negotiation riêng từng sidecar, flag mặc định off, consumer
allowlist exact version. Review draft → chốt release version mới (không bật `-draft`)
→ triển khai validators/evaluator Huy + storage/ACL/DTO Đại → offline+staging negative
tests → human pilot → approval rollout. Lưu sidecars độc lập, không migration mutate
parent payload. Rollback tắt flag/version consumer, giữ records audit, phục vụ parent
accepted còn đúng revision. Không suy rằng absence là zero confidence hay false.

## Human annotation envelope và crosswalk

Hiện `HumanEvaluationRecord` có artifact_id, gold_record_id, prediction_sha256,
correctness, grounding, annotation_status, rubric_version, concept_ids,
annotator_ref(nullable), reviewed_at(nullable aware datetime). **Không có artifact
revision field**; thêm trực tiếp sẽ bị forbid. CLI ContentReviewBinding hiện nhận
review_id/gold_record_id/rubric và explicit labels, không nhận fingerprint/revision
do client tự khai. Exporter tự resolve đúng owner/document/revision/candidate.

Manifest nghiên cứu riêng đề nghị `human-annotation-manifest/0.1.0-draft`:
annotation_id ID; prediction_family=V1Content/V2QA; prediction_id ID; gold_id ID;
artifact_fingerprint SHA256; artifact_revision ID; source_revision SHA256;
rubric_version ID; annotation_status draft/human_reviewed/developer_fixture;
correctness correct/incorrect/uncertain; grounding supported/unsupported/uncertain;
annotator_ref ID/null; annotated_at timezone/null; adjudication_status
pending/agreed/adjudicated; crosswalk_ref ID; permission_ref ID. Fields required,
null chỉ reviewer/time khi draft. Crosswalk row: gold_id, prediction_family,
prediction_id, artifact_fingerprint, artifact_revision, source_revision,
review_id nullable, scope_ref, rubric_version. Không có answer/rationale public.

Huy cung cấp gold đúng rubric, prediction crosswalk và labels thực sau gán nhãn;
Đại exporter cung cấp immutable revisions/fingerprint và permission-scoped export.
V1→V2QA không nối theo document/title giống nhau. Verified correction note mặc định
draft/uncertain; human_reviewed cần explicit annotation, độc lập người báo lỗi,
source hiện hành và đúng family. Một label đúng ở prediction cũ không có hiệu lực
khi model sinh lại. Manifest này chưa phải CLI input, cần adapter review riêng.
Không có gold/annotations mới được tạo trong lượt này.
