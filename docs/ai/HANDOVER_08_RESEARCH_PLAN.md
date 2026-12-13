# Research/evaluation — kế hoạch và giới hạn bằng chứng

Ngày 13/12/2026. **PROPOSED/DRAFT**; không có corpus người dùng, human gold mới,
OCR/model inference hoặc phép đo chất lượng thực trong đợt này. Số liệu test ở
[review](HANDOVER_08_REVIEW.md) là software/fixture checks. Không hiệu chỉnh BKT,
DQS, Quality Gate hoặc acceptance thresholds.

## OCR, text layer và formula

Parser hiện dùng PyMuPDF text extraction. H07 fixture đã chứng minh scan→needs_ocr,
OCR chưa cấu hình→ocr_unavailable, sai ToUnicode có thể vẫn tạo printable text.
H08 không lặp live PDF regression đã được Đại xác nhận. Gold text chỉ được đối
chiếu với rendered page/raw source được giữ hash; không sửa text để làm quote khớp.

| Candidate | Mục đích nghiên cứu | Chi phí/hiệu năng và điều chưa biết |
| --- | --- | --- |
| PyMuPDF text layer hiện có | baseline, kiểm glyph/ToUnicode và source mapping | không cần inference; không phát hiện hết mapping sai; accuracy chưa đo |
| Tesseract 5 + vie/eng pinned data | baseline OCR local cho scan tiếng Việt | CPU candidate; RAM/latency/CER chưa đo; font/layout khó cần phân tầng |
| PaddleOCR pipeline pinned version/weights | candidate OCR/layout và bảng | CPU/GPU tradeoff phải đo cùng hardware; weights/license/language coverage kiểm riêng |
| PP-FormulaNet/UniMERNet qua PaddleOCR | candidate formula LaTeX có cấu trúc | tách recognition khỏi semantic equivalence; chưa download/chạy/định giá |

Tesseract có dữ liệu tiếng Việt `vie` trong [tài liệu chính thức](https://tesseract-ocr.github.io/tessdoc/Data-Files-in-different-versions.html).
PaddleOCR công bố pipeline formula với PP-FormulaNet/UniMERNet và output LaTeX trong
[tài liệu dự án](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/pipeline_usage/formula_recognition.en.md).
Code PaddleOCR dùng Apache-2.0 theo [repository](https://github.com/PaddlePaddle/PaddleOCR);
điều này không tự cấp quyền cho mọi corpus, font hay checkpoint phụ thuộc. Đây là
candidate selection, không dùng số benchmark của vendor làm kết quả EduMind.

Các phép đo độc lập:

| Metric | Định nghĩa/evaluator đề nghị | Khi không đủ evidence |
| --- | --- | --- |
| Engine confidence | số engine báo, lưu thang gốc, version và aggregation/calibration | null/not_applicable trên text layer; không đổi tên thành accuracy |
| Character integrity | heuristic ký tự lỗi / non-whitespace hiện hành | text rỗng→null; printable substitution có thể không bị phát hiện |
| CER | (substitutions+deletions+insertions)/gold character count | thiếu/rỗng gold→null/not_evaluated; CER có thể >1 |
| Text layer integrity | đối chiếu rendered glyph/transcription với Unicode map, coverage và reading order | cảnh báo mapping_unknown/needs_review khi chưa đối chiếu |
| Formula exact match | exact canonical token/AST representation theo quy tắc freeze | không có gold/parser→null |
| Formula semantic accuracy | equivalence có assumptions/domain/units được adjudicate hoặc evaluator phù hợp | symbolic parser không biết hoặc mất domain→uncertain/null |
| Document extraction quality | báo riêng per-stratum CER, order/table/formula và coverage | không trộn thành DQS học liệu hoặc một confidence giả |

Implementation evaluator **đề nghị sau duyệt**, interface thuần:

```text
evaluate_text(prediction, gold_or_none, normalization_revision) -> Metric + diagnostics
evaluate_formula(prediction_ast, gold_ast, assumptions, evaluator_revision) -> verdict
evaluate_page(source_hash, page_id, raw_text_hash, gold_revision, engine_run) -> PageMeasurement
```

Text evaluator: lưu raw prediction và gold ở private corpus; normalize theo
`text-integrity-v1-draft` (NFC; chuẩn line endings; giữ dấu, chữ hoa, punctuation;
không tự collapse math whitespace hoặc sửa lỗi). Chạy Levenshtein trên Unicode
code points, ghi substitution/deletion/insertion và denominator. Chạy riêng raw
và normalized CER để không che lỗi normalization. Per-page CER; corpus micro CER
= tổng edit distance/tổng gold chars, macro CER báo riêng. Không lấy trung bình
confidence thành CER. Grapheme-cluster CER nếu cần là metric/version khác.

Formula evaluator `formula-structure-v1-draft`: annotate bbox/page, transcription
LaTeX, tree structure, superscript/subscript, fraction/numerator/denominator, dấu,
units và domain assumptions. Canonicalizer chỉ loại markup vô nghĩa đã được duyệt;
không đổi dấu/đơn vị/quan hệ. Exact match và semantic equivalence tách số liệu.
Parser failure/unsupported notation giữ not_evaluated, không mặc định sai/đúng.
Chạy human review công thức phức tạp trước khi đề nghị CAS/semantic model.

Gold format đề nghị `page-gold/0.1.0-draft`: permission_ref, document/source SHA256,
page_number, image hash/DPI/rotation/crop, raw transcription, normalization revision,
reading_order[], regions[{bbox,type,text}], formulas[{bbox,latex,ast_ref,assumptions}],
annotator_ref, timezone timestamp, annotation_status, adjudication status, gold hash.
Raw gold không commit. Fixtures tự biên soạn ở [research_cases.json](../../ai_core/tests/fixtures/handover_08/research_cases.json)
gồm missing/empty gold, insertion CER>1, wrong printable glyph và lost superscript;
expected values là design vectors, **OCR evaluator chưa triển khai/chạy**.

Failure strata: scan blur/skew/rotation, mixed text/image, ToUnicode thiếu/sai,
combining marks/NFD, ligatures, hai cột sai reading order, table cell adjacency,
formula inline bị linearize, repeated headers, quote cross-page và empty page.
Acceptance proposal: reference integrity/permissions/version checks 100% trên safety
fixtures; uncertainty phải giữ null; so baseline bằng paired document bootstrap.
CER/formula numeric release targets phải được định trước với Product trên validation
split, hiện null/chưa duyệt; không tuyên bố OCR production-ready khi thiếu tiêu chí.
Chi phí so local CPU/GPU seconds, peak RAM/VRAM, cold/warm p50/p95, energy/cloud rate
nếu có bảng giá, chi phí annotation. Không tải model hoặc gọi dịch vụ OCR trả phí.

## Guidance/hint/distractor rubric

`guidance-v1-draft`, chấm **từng hint, toàn chuỗi hint và từng distractor**. Candidate
text/source/key chỉ cho annotator có quyền, không gửi key vào prompt sinh hint public
nếu không có protocol chống leakage được duyệt. Review riêng trước và sau submit.

| Dimension | Nhãn đề nghị | Cách chấm / failure |
| --- | --- | --- |
| Evidence grounding | supported/unsupported/uncertain | mọi factual detail có exact provenance và entailment |
| Semantic correctness | correct/incorrect/uncertain | không đảo quan hệ, negation, điều kiện, formula hoặc unique key |
| Pedagogical usefulness | 0/1/2/3 hoặc not_evaluated | 0 vô ích/sai; 1 nhắc chung; 2 gợi bước suy luận; 3 scaffold phù hợp mức học; cần human review |
| Semantic/answer leakage | none/direct/indirect/cumulative/uncertain | key phrase/option letter, paraphrase/translation, loại hết distractors, citation lộ key |
| Distractor plausibility | 0/1/2/3 hoặc not_evaluated | 0 vô nghĩa; 1 dễ loại; 2 misconception hợp lý; 3 cùng concept/mức độ, không ambiguity |
| Distractor rationale | supported/unsupported/uncertain/not_evaluated | lý do riêng từng option, evidence đúng; khác key không phải bằng chứng lý do sai |

Evaluator proposal: (1) deterministic ACL/revision/source/option membership checks;
(2) substring/option-letter heuristic chỉ phát hiện positive leak, không chứng minh
absence; (3) semantic entailment + combined-hint leakage evaluation; (4) human dual
annotation/adjudication. Không có human gold thì chưa có precision/recall của evaluator.
Regex không được cấp "pass" semantic leakage. Trạng thái reviewer uncertain→withhold.

Acceptance fixtures trong research_cases: neutral method hint chưa qua review vẫn
needs_review; direct/translated/paraphrased key, cumulative elimination, foreign/
missing evidence, stale options, unsupported per-option rationale và source-handle
leak. Private feedback khi chưa grade/khác owner→withhold. Fixture `formula_public_view`
H07 kiểm DTO hiện tại, không phải đo rubric mới. Backend phải kiểm cả polling,
SSR/hydration và cache; việc này thuộc Đại sau duyệt contract, chưa test browser mới.
Ba câu hỏi tĩnh frontend là template, không phải evaluated AI guidance.

Đề nghị release safety set: zero confirmed leaks/stale/foreign disclosures, mọi
distractor có supported rationale hoặc explicit withheld; pedagogical target và
false-negative leakage rate cần human adjudication/CI. Zero trong sample nhỏ không
chứng minh risk zero trên population. Chưa công bố guidance production-ready.

## V1 consistency/grounding và DQS null

Source: `quality/scoring.py`, `quality/service.py`,
`backend/app/services/quality_review.py`, `backend/app/services/learning.py`.
`semantic_review=completed` chỉ chứng minh adapter tạo evaluators từ response hợp lệ;
response có thể vẫn uncertain, hoặc supported bị hạ uncertain khi quote/evidence ID
sai. Nếu bất kỳ claim không supported thì adapter còn hạ consistency consistent→uncertain.
Sau đó DQSCalculator trả null nếu bất kỳ trong sáu components thiếu. Đây là cơ chế
đúng; không lấy completed làm acceptance. H08 replay test trực tiếp adapter cho
uncertain/bad quote/supported và giữ gate hiện hành.

| Component | Hiện thực có thể đo | Giới hạn/cần bổ sung |
| --- | --- | --- |
| Format validity | schema 0/1 | không phải correctness |
| Completeness | required structural fields | chưa đo conceptual completeness |
| Grounding | exact claims hoặc independent injected reviewer | uncertain→null; đúng reference chưa đủ entailment |
| Consistency | exact/external consistent hoặc contradiction | missing/uncertain→null |
| Coverage | concept intersection có reference scope | source registry thiếu sẽ giới hạn ý nghĩa; không thay human gold coverage |
| Uniqueness | exact/normalized, semantic candidates | semantic ambiguity có thể chưa đánh giá |
| DQS | đủ 6 score, trọng số .25/.20/.20/.15/.10/.10 | threshold uncalibrated, không fake score còn thiếu |

Không có raw live report nên **không xác nhận chính xác component values** của hai
jobs V1 Đại đã chạy. Báo cáo Đại ghi thiếu grounding/consistency; kết luận code
giải thích được hành vi, chưa là audit từng prediction đó. Warnings
`answer_content_grounding_rubric` và `acceptance_thresholds_not_calibrated` là giới
hạn rubric/policy, không phải báo lỗi transport. Factual claims V1 MCQ hiện gồm key
và explanation; stem/distractors không tự được đánh giá trọn vẹn bởi rubric này.

Data adapter cần export riêng tư: candidate exact fingerprint/revision/mode, unit
IDs/content/source revision, EvidenceReferences và raw-verified spans, từng claim
index/text hash/verdict/evidence ID/quote validity, reviewer requested/resolved model,
prompt/rubric revision, coverage scope/reference concepts, peer-set identity cho
uniqueness, per-component values/missing reasons và final gate decision. Không cần
đưa raw answers/rationale/PII vào Git. Thêm diagnostics phải qua versioned sidecar,
không tự thay backend API. Test H08 kiểm evaluated/partially/not evaluated; not
evaluated semantic components vẫn có thể có format score, không đánh đồng tất cả null.

Rubric `content-grounding-consistency-v1-draft`: claim-level exact support/entailment,
contradiction, negation, quantifier, subject/object direction, causal vs correlation,
domain/units, hallucinated details; item-level one correct option, distractor quality,
question-answer compatibility; annotation giữ cả uncertain. Corpus đối chứng có
paraphrase supported, unsupported sentence có valid citation, wrong direction,
multi-claim explanation chỉ được support một phần và no-evidence abstention.
Semantic evaluator mới chỉ là proposal; chưa chạy human benchmark.

## Human evaluation integration

Existing adapters: content_reviews, HumanEvaluationRecord, CLI
`--content-review-bindings`, `content_human_evaluations.json`; version/owner/fingerprint
guards đọc được trong code. H08 kiểm direct adapter giữ verified note=draft/uncertain,
timezone validation và strict rejection của unapproved revision field. Không chạy
DB/export production hoặc giả human-reviewed record. V1 review không gán V2 QA.

Contract/crosswalk đầy đủ ở [contract proposal](HANDOVER_08_CONTRACT_PROPOSAL.md).
Research template chứa placeholders/null và `template_not_a_label`, **không phải
schema-valid import file**. Huy phải thay bằng gold IDs/prediction IDs/hash/revision
thật, rubric, actual annotator/timezone/status và adjudication record; Đại export
theo quyền. Dữ liệu correction note dùng làm candidate task, không mặc nhiên là gold.
Core HumanEvaluationRecord không chứa revision nên manifest companion phải giữ
revision guard của export, không silently thêm field vào record.

Hai người chấm độc lập, blinded model/config/candidate arm; người thứ ba adjudicate.
Annotator đọc nguyên nguồn có quyền, không thấy automated score trước quyết định.
Lưu nhãn trước/sau adjudication và version rubric; pilot disagreements cập nhật rubric
trên development, không sửa test-set labels theo model output để tăng điểm.

## Benchmark 10–30 PDF có quyền

Đề nghị pilot 10 PDF, mở rộng tối đa30 sau kiểm quyền/ngân sách. Không có file nào
đã được thu thập ngoài developer fixtures. CSDL 2 trang chỉ smoke, không đủ đại diện.
Nguồn ưu tiên: tài liệu tự biên soạn; giảng viên/chủ sở hữu ký cho phép xử lý/annotation;
OER chỉ sau kiểm license của **từng tài liệu, figures, font và redistribution**.
Không lấy PDF riêng tư, không tải corpus hoặc model trong vòng này.

Manifest mỗi PDF: document_id, SHA256, source URI/private reference, owner/permission
reference, permitted uses (local/external/redistribution), license version, retrieval
date, redaction review, strata[], language/domain, page_count, split, near-duplicate
group, parser/pipeline/model/registry versions. Không commit raw/private corpus.

Strata có thể overlap: text layer tốt; scan; Unicode/NFD/ToUnicode khó; nhiều chương;
công thức; bảng/nhiều cột; explicit relations có chiều; homonyms/ambiguous aliases.
Mục tiêu ≥2 documents mỗi stratum trong pilot nếu quyền cho phép, không cộng thành
16 documents độc lập. 10 PDF: dev6/validation2/test2 theo document groups; 30 PDF:
18/6/6. Không một trang/biến thể/near-duplicate nằm ở hai split. Nếu stratum thiếu
trong test thì báo giới hạn, không tự tạo tỷ lệ đại diện giả.

Sampling proposal: annotate 3 trang/PDF theo strata (30–90 trang), mọi relation trên
trang được chọn, tối đa4 summaries/chapter sets,4 flashcards và4 MCQ/PDF từ attempts
đã freeze. Giữ failed/rejected/abstained và đơn vị sampling gốc; hints tối đa3/MCQ,
chấm toàn bộ distractors của MCQ sampled. Người chấm không chỉ xem accepted subset.
Freeze candidate budget, retry, source context và generation parameters giữa arms.

| Metric | Numerator / denominator và reporting |
| --- | --- |
| Extraction correctness | correct unit / adjudicated units; annotation coverage / all emitted units |
| Evidence grounding | supported claims / decided claims; uncertain+missing reference+all claims báo riêng |
| Relation precision | matched directed (subject sense,predicate,object sense,evidence) triples / all predicted triples |
| Relation recall | matched triples / all gold triples trong annotated source scope; omitted relation tính FN |
| Summary factual correctness | correct atomic claims / decided claims; all claims/coverage/unsupported display text riêng |
| Flashcard/MCQ correctness | correct items / adjudicated; question,key,explanation uniqueness rubric; coverage riêng |
| Distractor quality | plausible/supported rationale counts / annotated distractors; withheld/null+total cần rationale |
| Hint leakage | leaked hint/chains / adjudicated hint/chains; annotator coverage và uncertain riêng |
| OCR CER | sum edit distance / sum gold chars; macro/per-stratum riêng |
| Formula accuracy | exact or adjudicated semantic correct / applicable gold formulas; parser failure/unknown riêng |
| Acceptance/rejection | accepted/needs_review/rejected/abstained/failed / all logical requests; candidate rates riêng |
| Cost/document | all physical calls incl retry/review tokens × dated model/tier price + measured compute; usage thiếu→null |
| Latency | per-stage/logical-request wall time p50/p95, cold/warm and cache hit/miss; n và timeout count |
| Failure distribution | count by stage/reason / all attempts, không lọc syntax/model failures |
| Reproducibility | identity/hash match on same inputs; output variability across controlled repetitions, semantic variance riêng |

Prediction matching relation dùng one-to-one matching đã freeze, predicate ontology
có version, không chấp nhận đảo direction. No predicted triples: precision null,
recall=0 nếu gold>0; no gold triples: recall null, false-positive count vẫn báo.
Không dùng field `unit_type` như gold semantic correctness.

Agreement trước adjudication: percent agreement + Cohen kappa cho nominal binary/
ternary verdicts (báo class prevalence), weighted kappa cho rubric ordinal; span
overlap/F1 cho evidence, concept-sense agreement riêng. Hơn2 người/missing labels
đề nghị Krippendorff alpha có implementation version. Agreement không phải accuracy.
CI bootstrap **theo document**, paired resampling giữa model arms, seed và số lần
resample freeze; không coi nhiều hints trong cùng PDF là độc lập. Với 2–6 test PDFs,
CI rất rộng/không ổn định; chỉ pilot exploratory, không claim superiority tổng quát.

Release research gates: permissions/identity complete; annotation coverage, number
of documents và uncertainty được công bố cạnh mọi metric; safety invariants zero
violations trong test set; quality/SLO targets đã duyệt trước holdout. Không thay
runtime thresholds từ pilot. BKT cần learner/time split, consent interaction,
log-loss/Brier/calibration riêng; benchmark PDF không hiệu chỉnh mastery hay chứng
minh learning gain. Không merge learner history bằng labels.

Reproduction packet private: corpus/permission manifest, commit+dependency lock,
source hashes, splits/seeds, request/resolved identities, configs/prompts/schema/
registry/evaluator versions, all attempts+usage+cache/latency, prediction hashes,
gold/reviewer/adjudication versions và analysis script version. Public share chỉ
aggregate safe report. Current measurements: all research quality, cost/document,
model latency, relation success rate, CER, formula accuracy, guidance quality,
human agreement và BKT calibration = **null/not_evaluated**.
