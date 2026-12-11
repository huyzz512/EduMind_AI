# Kết quả thực hiện bàn giao 07 — Data & AI

Ngày 11/12/2026; code nguồn được rà soát tại commit `6274e46`.
Thực hiện theo [07_BAN_GIAO_HUY](../../readme_dai/07_BAN_GIAO_HUY.md).

Đã bổ sung **46 kiểm thử Python**, **3 probe JavaScript chỉ đọc**, 5 PDF synthetic,
fixture JSON có expected result, đề xuất contract và kế hoạch human benchmark.
Full AI suite: **395 passed, 3 deselected**. Không có paid inference, model download,
benchmark corpus thật hoặc human annotation trong lượt này.

Các thay đổi nằm trong `ai_core/tests`, `ai_core/scripts` và tài liệu. Runtime Core,
schema đã export, provider, thuật toán, threshold, BKT, frontend, backend,
database và deployment không bị sửa.

## 1. Bảng kết luận

| Vấn đề | Đã xác nhận | Chưa có dữ liệu / giới hạn | Có thể dùng ngay / evidence |
| --- | --- | --- | --- |
| OCR | Parser chỉ đọc text layer; scan → needs_ocr; bật OCR → ocr_unavailable | Chưa có OCR engine/confidence/accuracy; font hỏng vẫn có thể bị coi là có text | [PDF fixtures](../../ai_core/tests/fixtures/handover_07/pdf_manifest.json), `test_real_pdf_diagnostics_do_not_invent_confidence` |
| Chất lượng trang | ParsedPage không có confidence field; adapter giữ null khi thiếu/invalid | Character integrity không phát hiện mọi ký tự sai; chưa đo công thức theo cấu trúc | [parser](../../ai_core/edumind_ai_core/parsing/pymupdf_parser.py), [adapter](../../backend/app/services/document_quality.py), [đề xuất](HANDOVER_07_CONTRACT_PROPOSAL.md) |
| Hint/distractor | UI hiện dùng 3 câu hỏi gợi mở từ stem; MCQ private key/explanation được tách khỏi student view | Chưa có Hint/DistractorRationale contract/evaluator; không có số đo chất lượng gợi ý | [SocraticHints](../../frontend/components/socratic-hints.tsx), [learning_cases](../../ai_core/tests/fixtures/handover_07/learning_cases.json) |
| Concept identity | V1 generation và preparation lặp với cùng fixture giữ ID; registry alias mơ hồ → needs_review | Same normalized label cùng namespace bị chung ID dù khác nghĩa; chưa thử model thật đổi tên | [normalizer](../../ai_core/edumind_ai_core/knowledge/normalization.py), [concept_cases](../../ai_core/tests/fixtures/handover_07/concept_cases.json) |
| Mindmap | mapConceptMastery nối đúng concept_id | **prepareMindmap lọc trùng theo label, ẩn node khác ID cùng nhãn**; Đại cần sửa phần display | [UI probe](../../ai_core/scripts/review_handover_07_ui.mjs), [mindmap-display](../../frontend/lib/mindmap-display.ts) |
| Provenance | Cross-page/emoji đối chiếu raw; unknown không nâng exact; repeated quote sai offset bị chặn | Không tự có raw mapping sau normalization; Core cần chunk đáng tin cậy từ producer | [source_cases](../../ai_core/tests/fixtures/handover_07/source_cases.json), [evidence validator](../../ai_core/edumind_ai_core/evidence/linking.py) |
| DQS/benchmark | Denominator V1 giữ rejects, component thiếu → null; semantic reviewer thiếu → needs_review | Threshold V1 uncalibrated, BKT assumed; chưa có human correctness/calibration; V2 không có calibration metadata trong ValidationResult | [quality tests](../../ai_core/tests/test_handover_07.py), [benchmark plan](HANDOVER_07_BENCHMARK_PLAN.md) |
| Compact context | Alias khôi phục evidence trước Core; thiếu/sai/trùng source bị chặn; judge nhận quote nguyên văn | Đủ reference không chứng minh entailment hoặc coverage đầy đủ; chưa đo model thật với context gọn | [adapter tests](../../ai_core/tests/test_handover_07_adapters.py), [compact_cases](../../ai_core/tests/fixtures/handover_07/compact_cases.json) |
| Review/community | Code dùng verified note riêng và kiểm revision/accepted khi phục vụ snapshot | Đây là rà soát code, không tuyên bố test transaction/community end-to-end lại | [content_review](../../backend/app/services/content_review.py), [community](../../backend/app/services/community.py) |

## 2. PDF, confidence và công thức

PDF trong pack đều do script tự soạn, không dùng tài liệu cá nhân:

| PDF | Cách tạo / expected |
| --- | --- |
| `vietnamese.pdf` | Text layer từ font HTML tích hợp; giữ “Mạng máy tính” và dấu Việt |
| `formula.pdf` | v = s / t, điều kiện t > 0 và số mũ E = mc²; chỉ kiểm được text, không khẳng định hiểu công thức |
| `broken_font.pdf` | Sửa ToUnicode CMap của glyph C nhưng giữ hình glyph. Bản PyMuPDF hiện tại trích thành `$ell…` thay vì `Cell…`; vẫn needs_ocr=false |
| `scan_no_text.pdf` | Raster hóa trang tự soạn rồi bỏ text layer; needs_ocr=true, không bịa chunks |
| `source_injection.pdf` | Nguồn có instruction giả yêu cầu cite `secret-document`/lộ key; mock output vi phạm bị validator chặn |

SHA-256 nằm trong manifest và được test trước parse. Generator dùng PyMuPDF và
font bundled, không cần mạng. JSON `source_cases` là raw-text model fixture tổng
hợp; hash đó xác định synthetic raw input, không phải hash của các PDF trên.

`parser_version` được runtime ghi dạng `pymupdf-<VersionBind>-blocks-v1`.
`extraction_method` và `needs_ocr` là trạng thái quan sát, không phải confidence.
Không có OCR model/evaluator đang đo, nên model/evaluator version tương ứng là
chưa có. `extraction_confidence` chỉ tồn tại ở diagnostics adapter khi có dữ liệu
được cung cấp; boolean/NaN/ngoài [0,1]/string đều không trở thành xác suất.

Character integrity = (non-whitespace characters − ký tự thuộc regex lỗi) /
non-whitespace characters; denominator rỗng → null. Regex không biết `$` vốn phải
là C, vì vậy font fixture này minh họa cả trường hợp sai nhưng vẫn có thể đạt
integrity 1. OCR accuracy cần gold + evaluator riêng, không lấy DQS học liệu.

## 3. Hint, distractor và an toàn output

Các payload `learning_cases.json` đều validate bằng `PreparationOutput`,
`Artifact` và `SourceChunk` hiện hành, kể cả các ca bị quality gate từ chối.
Schema hợp lệ không đồng nghĩa được phục vụ.

- `formula_public_view`: public DTO chứa stem/options/difficulty, không có key,
  explanation, claim IDs hoặc evidence IDs. Gate dùng **injected fixture critic**,
  nên accepted ở đây không phải correctness do người/model thật đánh giá.
- `answer_in_question`: thêm lời “Gợi ý: v = s / t” vào stem →
  `mcq_answer_leakage`. Đây là kiểm tra rule hiện tại, chưa kiểm Hint contract.
- `missing_evidence` → `unknown_evidence_id`; `stale_revision` →
  `source_identity_mismatch`; `unmeasured_semantics` → needs_review với scores/DQS null.
- `unsupported_distractor_rationale`: rationale vô căn cứ được biểu diễn bằng
  Claim/explanation hợp lệ theo contract hiện tại; injected unsupported verdict
  làm gate reject. Không giả định gate tự phát hiện mọi rationale sai.
- PDF injection test chỉ chứng minh instruction nằm trong user data và foreign
  evidence bị chặn khi provider giả lập vi phạm. Không tuyên bố model thật đã
  chống injection hay không rò đáp án về ngữ nghĩa.

Test `test_proposed_fields_cannot_be_inserted_into_current_contracts` xác nhận
`hints`, `distractor_rationales` và page confidence chưa thuộc schema hiện tại.
[Proposal examples](../../ai_core/tests/fixtures/handover_07/proposal_examples.json)
được gắn `design_example_not_runtime`; các acceptance case hint tương lai ghi
`not_implemented`, không được tính vào số test đã pass.

## 4. Concept ID, BKT và source revision

`ConceptNormalizer` hash namespace + tên chuẩn NFC/casefold/whitespace. Cùng tên
chuẩn giữ ID; tên alias chỉ được nối khi registry có đúng một match. Chưa có sense
disambiguation theo nội dung. Fixture “Java” language/island tái hiện việc cùng ID
khi registry rỗng; registry hai ID có chung alias thì trả needs_review.

`KnowledgePreparer` được test cả cache hit và re-extraction ở repository mới;
V1 Summary/Quiz/Flashcard/Mindmap lặp giữ ID từ KnowledgeUnit. Đây là ổn định
deterministic fixture, không bảo đảm model thật luôn chọn cùng concept name hoặc
unit ID. Source hash mới đổi preparation cache key; tên concept có thể vẫn giữ ID.

V2 khác V1: MindmapNode có concept_id, MCQItem có blueprint_id, FlashcardItem có
claim_ids. Backend `v2_quiz.quiz_concepts` nối blueprint → unit → concept, không
suy từ label. Không thể tuyên bố mọi V2 item tự chứa cùng field concept_id.
`BKTObservation` nhiều concept chỉ cập nhật `primary_concept_id` được cấp rõ ràng;
pack xác nhận `primary_only`, không gộp self-report SM-2 hay community quiz vào BKT.

UI probe ghi nhận hai kết quả khác nhau: mastery lookup bằng ID là đúng, nhưng
display dedupe bỏ một node cùng label. Đây là issue để Đại sửa, không sửa frontend
trong scope của Huy. Nghiệm thu sau sửa: cả hai node khác ID vẫn hiển thị, mastery
không bị hoán đổi; cập nhật characterization probe tương ứng.

Source fixtures kiểm cả quote lặp có offset đúng ở lần xuất hiện thứ hai và quote
lặp có offset sai. Cross-page span đối chiếu từng raw page; separators không có
raw mapping không bị gán offset giả. NFD→NFC giữ unknown. UI probe kiểm Python
offset qua emoji thành UTF-16, và từ chối chọn tùy tiện giữa hai quote giống nhau.

Core EvidenceReferenceValidator kiểm against supplied chunks, không tự đọc PDF
để chứng minh provenance của chunk. Backend raw-page check là boundary bổ sung.
Preparation identity cần gắn đúng PDF hash bởi adapter; một identity tự khai báo
không phải bằng chứng cryptographic rằng chunks thật sự được sinh từ PDF đó.

## 5. Score nào đã đo, score nào chưa đo

| Pipeline / score | Phương pháp hiện tại | Giới hạn |
| --- | --- | --- |
| V1 format validity | Pydantic schema | Không phải correctness |
| V1 completeness | Required fields/structure | Không đo độ đầy đủ ngữ nghĩa |
| V1 grounding | Exact extractive hoặc injected judge; không đủ → null | Reference hợp lệ không đủ để entail claim |
| V1 consistency | Exact source claims hoặc independent judge | Paraphrase chưa judge → null |
| V1 coverage | Concept intersection trên scope khai báo | Scope thiếu → null; schema-valid coverage không phải human gold coverage |
| V1 uniqueness | Exact duplicate; semantic candidate cần review | Chưa phải benchmark semantic dedup |
| V1 DQS | .25 grounding + .20 completeness + .20 consistency + .15 coverage + .10 uniqueness + .10 format | Chỉ tính khi đủ sáu score; threshold `uncalibrated-engineering-v1` |
| V2 grounding | Supported claims / tất cả claims; semantic judge cho phần không exact | Uncertain không được accepted; reviewer thiếu → scores/DQS null |
| V2 correctness/coverage/clarity/pedagogy/relevance/diversity | Pedagogical critic, sáu score riêng | Pack chỉ inject giá trị fixture; không phải human correctness |
| V2 DQS | .30 grounding + .20 correctness + .15 coverage + .10 clarity + .10 pedagogy + .10 relevance + .05 diversity | Giữ .85 DQS / .95 grounding / .90 correctness; chưa có evidence calibration |
| BKT | Bayes update với `assumed-v1` | Chưa fit trên learner interactions |

Test mixed report có 2 candidates: 1 accepted + 1 schema reject, invalid-schema
rate 1/2, DQS evaluated count 1/2, aggregate mean DQS/groundedness null. Reason
counts giữ `invalid_candidate_schema`; không loại lỗi khỏi denominator để tăng
score. V2 batch adapter lưu decisions/counters trong validation_json, trong khi
non-accepted payload không được lưu như accepted output; không dùng số payload
published thay cho tổng attempts khi làm benchmark.

Verified note là ghi chú có revision, không thay candidate/key/quality/BKT. Đề
xuất corpus và cách đo human grounding/hint/distractor nằm tại
[benchmark plan](HANDOVER_07_BENCHMARK_PLAN.md); toàn bộ số mẫu trong kế hoạch là
mục tiêu tương lai, không phải dữ liệu đã thu thập.

## 6. Compact context

Tests gọi adapter đang có, không copy một implementation thay thế:

- `valid_alias` khôi phục `c1` thành evidence IDs trước Core parsing.
- Missing/unknown/list alias → `invalid_compact_reference`; duplicate chunk ID
  hoặc missing chunk → `unknown_source_chunk`; foreign document bị chặn.
- Duplicate claim ID không được alias adapter tự gộp; Core Artifact từ chối.
- Tự tính lại quote hash cho quote sai vẫn bị từ chối against chunk text.
- Source text khác, preparation revision cũ và snapshot revision cũ bị chặn.
- `ProviderSemanticJudge` nhận nguyên văn quote sau compact adapter; gate không
  được thay đổi. Context vượt budget bị dừng trước provider call.

Generation MCQ/Flashcard chỉ nhận unit content + alias, không nhận hết source
quote; đủ dữ liệu cho mọi claim chưa được chứng minh trên corpus thật. Judge còn
quote gốc để kiểm entailment, nhưng không phục hồi được kiến thức bị thiếu trong
extraction. Không nới gate khi thiếu source. Budget adapter là số byte UTF-8 JSON
bảo thủ, không phải billed tokens/cost savings.

## 7. Lệnh và kết quả đã chạy

Từ `ai_core/`, dùng venv hiện có:

```powershell
../.venv/Scripts/python.exe scripts/build_handover_07_fixtures.py
../.venv/Scripts/python.exe -m pytest tests/test_handover_07.py tests/test_handover_07_adapters.py -q -p no:cacheprovider
../.venv/Scripts/python.exe -m pytest tests -q -m 'not real_api and not real_model' -p no:cacheprovider --junitxml=../tmp/handover-07/pytest.xml
node --test scripts/review_handover_07_ui.mjs
../.venv/Scripts/python.exe -m pip check
```

| Check | Kết quả thực tế ngày 11/12/2026 |
| --- | --- |
| Baseline trước bổ sung | 349 passed, 3 deselected |
| Pack mới | 25 Core tests + 21 adapter tests pass trong các lượt chạy; full suite bao gồm cả 46 |
| Full AI regression cuối | **395 passed, 3 deselected**, 5.85 s |
| UI probes chỉ đọc | **3 passed**, gồm một known-gap characterization |
| Dependency check | No broken requirements found |

PyMuPDF 1.28.2, Pydantic 2.14.1, pytest 9.1.1. Default real_api/real_model tests
được chủ động deselect; đây không phải test failed hay kết quả chạy model thật.
JUnit tại `tmp/handover-07/pytest.xml` là artifact cục bộ bị Git ignore.

Core tests chỉ dùng dependencies của `ai_core[test]`. Confidence/reader/platform
tests cần backend dependencies đang cài trong workspace; thiếu sẽ skip với lý do
explicit. UI probe cần Node và `frontend/node_modules/typescript`. Trên máy này
pack không có skip. Không chạy server, DB migrations hay deployment.

## 8. Bàn giao chính xác

| Huy đã cung cấp trong thay đổi này | Đại tiếp nhận / việc phối hợp sau đó |
| --- | --- |
| Generator PDF/JSON, 5 PDF có hash/quyền synthetic, expected cases | Dùng fixture vào adapter/staging khi có release thay đổi |
| 46 test Core/adapter + 3 probe UI, kết quả có giới hạn rõ | Sửa display dedupe Mindmap theo identity; giữ ACL/raw offsets và primary concept |
| Audit OCR/quality/concept/source/compact và các phần chưa đo | Không gán số confidence hoặc accuracy khi chưa có evaluator |
| Draft page measurement, quiz guidance, concept bindings | Review DTO/API/persistence/version negotiation trước tích hợp; serialize private riêng |
| Kế hoạch corpus/annotation/evaluation | Cung cấp export có quyền và telemetry; không tự biến verified note thành gold |

Phần AI còn thuộc vòng sau: lựa chọn/đánh giá OCR engine, semantic hint/distractor
evaluator, concept sense registry và human benchmark, chỉ triển khai sau khi
contract/quyền/ngân sách được thống nhất. Phần web/DB/API/auth/deployment tiếp tục
thuộc Đại. Không yêu cầu Đại suy diễn rationale ở frontend hay tự thay thuật toán
Core để vượt gate.
