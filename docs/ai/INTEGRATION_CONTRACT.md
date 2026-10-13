# Contracts tích hợp AI — đề xuất để phối hợp với Phạm Quốc Đại

Ngày: 13/10/2026 (Asia/Saigon). Tài liệu này mô tả schema nội bộ và thiết kế tương lai, chưa phải REST API, database schema hoặc thỏa thuận đã được Đại phê duyệt. Các breaking changes phải thống nhất trước khi backend/worker/migration phụ thuộc vào schema.

## Quy ước chung

- `R`: bắt buộc. `O`: tùy chọn, mặc định ghi tại bảng. Trong JSON, tuple được serialize thành array. `str+`: chuỗi không rỗng sau trim; ID là `str+`. Trường không khai báo bị từ chối trong model hiện tại. Số nguyên count/index không nhận bool hoặc string như một số hợp lệ.
- `sha256`: 64 ký tự hexadecimal chữ thường. Validator hiện tại chỉ kiểm tra định dạng, chưa đọc bytes để chứng minh checksum. Reference là chuỗi opaque; không tự suy đoán filesystem, bucket, quyền truy cập hoặc tải URL.
- Version đã triển khai: Literal `schema_version="0.1.0"`, có default. Version tương lai: **đề xuất 0.1.0**, chưa có model/JSON Schema trong code. Package version tách khỏi schema, dataset, pipeline, prompt, model revision và parameter version.
- Trang bắt đầu từ 1. Offset raw là half-open `[start,end)` theo ký tự Unicode trong `raw_text`, không phải byte hoặc cleaned offset. Offset thiếu được để null; không giả lập một span chính xác.
- Timestamps tương lai dùng ISO 8601 UTC có timezone. Score/probability phải hữu hạn, không NaN/Infinity; interval [0,1] áp dụng khi có định nghĩa probability hoặc normalized metric. Similarity không tự coi là probability.
- Mọi ví dụ bên dưới là dữ liệu nhỏ do người phát triển tự soạn để minh họa contract; hash, IDs, storage references, model metadata và nội dung không đại diện dataset đã thu thập, inference thật hoặc benchmark.
- Mọi input PDF/context là untrusted data. AI không làm theo chỉ dẫn trong tài liệu, không thực thi mã, không phát lộ secrets. Đại kiểm tra authorization và materialize nguồn trước khi gọi package. Log chỉ nên chứa IDs/error codes/version; tránh raw text, đường dẫn, URL có token và learner PII.
- Với đề xuất chưa triển khai, error codes là thiết kế, không phải exception thực đã có. Required field thiếu gây schema error; optional thiếu là null/empty/default đúng bảng. Không điền evidence, metric hoặc credentials phỏng đoán.

## 1. Input Document Reference — đã có Pydantic model

Producer: storage/job adapter của Đại; consumer: parser của Huy. Model: `edumind_ai_core.contracts.documents.DocumentReference`. Version: 0.1.0 nội bộ.

| Field | Type | Required/default | Validation |
| --- | --- | --- | --- |
| schema_version | Literal `0.1.0` | O, `0.1.0` | Version khác bị từ chối |
| document_id | str+ | R | Không rỗng |
| source_ref | str+ | R | Opaque, không tự resolve/download |
| sha256 | str | R | 64 hex chữ thường |
| dataset_version | str+ | R | Không rỗng |
| title, language | str+ hoặc null | O, null | Không dùng chuỗi rỗng thay null |
| page_count | strict int > 0 hoặc null | O, null | Chưa biết là null |

Input minh họa từ caller:

```json
{"document_id":"doc-demo","source_ref":"storage:demo.pdf","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","dataset_version":"pilot-demo"}
```

Output `DocumentReference.model_dump(mode="json")`:

```json
{"schema_version":"0.1.0","document_id":"doc-demo","source_ref":"storage:demo.pdf","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","dataset_version":"pilot-demo","title":null,"language":null,"page_count":null}
```

Lỗi/thiếu dữ liệu: missing ID/reference/hash/dataset version, hash sai, page count không dương, field lạ hoặc schema version sai gây `pydantic.ValidationError`. Optional null chưa xác minh metadata, không trở thành giá trị suy đoán. Reference hợp lệ về schema không chứng minh nguồn tồn tại hoặc quyền sử dụng.

## 2. Parsed Document — đã có models và Protocol, chưa có parser engine

Producer: implementation `DocumentParser` của Huy trong Phase 1; consumer: cleaning/chunking của Huy và persistence adapter của Đại. Version: 0.1.0 nội bộ. Hiện chỉ kiểm định output model; chưa parse PDF thực.

Interface đã có:

```python
def parse(
    source: bytes | pathlib.Path,
    *,
    reference: DocumentReference,
    config: AIConfig,
) -> ParsedDocument: ...
```

Caller cung cấp approved bytes/local path sau khi resolve storage. Implementation tương lai phải kiểm tra giới hạn bytes/pages và checksum, giữ raw/order, phát `ParserError` với `code` và `document_id`. Protocol không tự thực thi các điều kiện này.

| Model.field | Type | Required/default | Validation |
| --- | --- | --- | --- |
| ParsedDocument.schema_version | Literal `0.1.0` | O, `0.1.0` | Không nhận version khác |
| document_id, dataset_version, pipeline_version, parser_version | str+ | R | Không rỗng |
| created_at | AwareDatetime, ISO8601 có timezone | R | Timestamp không có timezone bị từ chối; caller nên dùng UTC |
| processing_config | AIConfig | R | Ghi cấu hình không secret; pipeline_version khớp document |
| sha256 | str | R | 64 lowercase hex |
| page_count | strict int > 0 | R | Bằng số pages |
| pages | tuple[ParsedPage] | R | Liên tục, đúng thứ tự từ 1 đến page_count |
| status | `parsed` hoặc `needs_ocr` | R | needs_ocr nếu bất kỳ page.needs_ocr=true |
| warnings | tuple[str+] | O, [] | Diagnostics chưa có code enum |
| ParsedPage.page_number | strict int > 0 | R | Khớp trang trong document |
| raw_text | strict str | R | Có thể rỗng khi needs_ocr=true; raw không usable không chứa text blocks |
| blocks | tuple[TextBlock] | O, [] | Index unique/increasing, ID unique toàn document |
| needs_ocr | strict bool | O, false | Trang không có text usable phải true |
| extraction_method | `text_layer`, `ocr`, `none` | O, text_layer | none không chứa extracted text/blocks |
| warnings | tuple[str+] | O, [] | OCR phải có `ocr_unverified` |
| TextBlock.block_id | str+ | R | Unique toàn document |
| page_number, block_index | strict int > 0, strict int ≥ 0 | R | Parent page khớp, index tăng |
| text | strict str, length ≥ 1 | R | Giữ nội dung raw; không trim thay raw |
| bbox | BoundingBox hoặc null | O, null | `{x0,y0,x1,y1}` hữu hạn, x1≥x0, y1≥y0 |
| raw_start, raw_end | strict int ≥ 0 hoặc null | O, null | Có cả hai hoặc không có; end>start; page substring khớp text |

Input invocation minh họa; `reference` là output nhóm 1, bytes dưới đây chỉ mô tả loại tham số:

```python
result = parser.parse(pdf_bytes, reference=reference, config=AIConfig())
```

Output minh họa tự soạn, không phải kết quả parser thật:

```json
{"schema_version":"0.1.0","document_id":"doc-demo","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","dataset_version":"pilot-demo","pipeline_version":"0.1.0","parser_version":"fixture-only","created_at":"2026-10-13T00:00:00Z","processing_config":{"pipeline_version":"0.1.0","max_document_bytes":52428800,"max_pages":500,"ocr_enabled":false,"chunk_size_tokens":512,"chunk_overlap_tokens":64,"llm_model":"gemini-2.5-flash","llm_timeout_seconds":30.0,"llm_max_retries":2,"embedding_model":"BAAI/bge-m3","embedding_batch_size":8},"page_count":1,"pages":[{"page_number":1,"raw_text":"Đoạn minh họa.","blocks":[{"block_id":"block-demo","page_number":1,"block_index":0,"text":"Đoạn minh họa.","bbox":null,"raw_start":0,"raw_end":14}],"needs_ocr":false,"extraction_method":"text_layer","warnings":[]}],"status":"parsed","warnings":[]}
```

Lỗi đã định nghĩa ở interface: `empty_input`, `invalid_pdf`, `encrypted_pdf`, `too_large`, `page_limit`, `io_error`, `hash_mismatch`, `dependency_unavailable`, `ocr_unavailable`. Chưa có implementation phát những lỗi này từ PDF. Pydantic chặn page_count/order sai, block/source offsets sai, OCR warning thiếu hoặc status không khớp. PDF hỏng không được giả lập bằng ParsedDocument thành công. Không có text thì `needs_ocr=true`; không biết BBox/offset thì null và giữ page/block provenance. Schema hiện chưa có `failed` document hoặc error envelope; Đại map exception vào processing job theo contract cần thống nhất.

## 3. Source Chunk — đề xuất, chưa có model/algorithm

Producer: Huy chunker; consumer: Huy extraction/retrieval và Đại repository. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version | str `0.1.0` | R |
| chunk_id, document_id, text | str+ | R |
| heading, section | str+ hoặc null | O, null |
| page_from, page_to | int > 0 | R |
| source_block_ids | list[str+] | R, ít nhất một |
| source_spans | list[{block_id:str+, raw_start:int≥0 hoặc null, raw_end:int≥0 hoặc null}] | R |
| token_count, chunk_index | int ≥ 0 | R |
| dataset_version, pipeline_version, parser_version, chunker_version, tokenizer_version | str+ | R |

Input mẫu: `{"document_id":"doc-demo","page_number":1,"raw_text":"Đoạn minh họa.","block_id":"block-demo","cleaned_text":"Đoạn minh họa."}` từ cleaning adapter; input request schema còn cần thiết kế cùng cleaning provenance.

Output mẫu:

```json
{"schema_version":"0.1.0","chunk_id":"chunk-demo","document_id":"doc-demo","text":"Đoạn minh họa.","heading":null,"section":null,"page_from":1,"page_to":1,"source_block_ids":["block-demo"],"source_spans":[{"block_id":"block-demo","raw_start":0,"raw_end":14}],"token_count":5,"chunk_index":0,"dataset_version":"pilot-demo","pipeline_version":"0.1.0","parser_version":"fixture-only","chunker_version":"fixture-only","tokenizer_version":"fixture-only"}
```

Validation đề xuất: text không rỗng; page_to≥page_from trong source document; IDs tồn tại; span khớp raw version, token_count do tokenizer có version tính; stable ID từ source+span+version, tránh trùng trong document. Lỗi: `empty_chunk`, `invalid_provenance`, `token_budget_exceeded`, `source_version_mismatch`. Thiếu heading/section để null và fallback theo paragraph/page/size; thiếu raw offsets dùng null+block mapping, không khẳng định exact character mapping. Không có provenance tối thiểu thì dừng, không tự tạo nguồn. Token count trong ví dụ chỉ là fixture.

## 4. Knowledge Unit — đề xuất

Producer: Huy extraction; consumer: Huy quality/RAG/generation và Đại repository. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, knowledge_unit_id, concept_id, concept_name, content, topic | str+ | R |
| unit_type | `concept`, `definition`, `fact`, `relation`, `procedure` | R |
| difficulty | int 1..3 hoặc null | O, null; rubric chưa chốt |
| source_document_id | str+ | R |
| source_chunk_ids, evidence_ids | list[str+] | R, ít nhất một khi đủ nguồn |
| confidence | finite float [0,1] hoặc null | O, null; chưa hiệu chuẩn |
| extraction_model, prompt_version, dataset_version, pipeline_version | str+ | R |
| extraction_status | `extracted`, `failed`, `needs_review` | R |
| validation_status | `pending`, `supported`, `unsupported`, `needs_review` | R |
| created_at | UTC ISO8601 | R |

Input mẫu: `{"chunk_ids":["chunk-demo"],"prompt_version":"extract-demo","requested_unit_types":["concept"]}` với SourceChunks thật được caller cung cấp.

Output mẫu:

```json
{"schema_version":"0.1.0","knowledge_unit_id":"ku-demo","concept_id":"concept-demo","concept_name":"Khái niệm minh họa","unit_type":"concept","content":"Đoạn minh họa.","topic":"demo","difficulty":null,"source_document_id":"doc-demo","source_chunk_ids":["chunk-demo"],"evidence_ids":["evidence-demo"],"confidence":null,"extraction_model":"fixture-only","prompt_version":"extract-demo","dataset_version":"pilot-demo","pipeline_version":"0.1.0","extraction_status":"extracted","validation_status":"pending","created_at":"2026-10-13T00:00:00Z"}
```

Validation: enum/type, IDs tham chiếu source, evidence linking và dedup giữ provenance; confidence không chứng minh truth. Difficulty đề xuất 1 nhớ định nghĩa, 2 giải thích/áp dụng trực tiếp, 3 suy luận nhiều bước, cần gold rubric trước dùng chính thức. Lỗi: `llm_schema_invalid`, `provider_timeout`, `rate_limited`, `evidence_missing`, `concept_ambiguous`. Thiếu evidence không đưa vào knowledge units đã kiểm định; giữ lỗi/needs_review ở workflow, không chế ID. Thiếu confidence/difficulty giữ null. Retry hữu hạn; không tự merge concept bằng similarity.

## 5. Evidence Reference — đề xuất

Producer: Huy evidence linker; consumer: Huy grounding/context và Đại source-view adapter. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, evidence_id, document_id, chunk_id, dataset_version, source_text_version | str+ | R |
| page_from, page_to | int > 0 | R |
| source_block_ids | list[str+] | R |
| quote | str+ | R |
| raw_start, raw_end | int ≥ 0 hoặc null | O, null; cả hai cùng có |
| reference_status | `valid`, `invalid` | R |
| relevance_status | `relevant`, `irrelevant`, `not_evaluated` | R |
| support_status | `supported`, `unsupported`, `uncertain`, `not_evaluated` | R |

Input mẫu: `{"claim":"Đoạn minh họa.","chunk_id":"chunk-demo"}`.

Output mẫu:

```json
{"schema_version":"0.1.0","evidence_id":"evidence-demo","document_id":"doc-demo","chunk_id":"chunk-demo","dataset_version":"pilot-demo","source_text_version":"raw-demo","page_from":1,"page_to":1,"source_block_ids":["block-demo"],"quote":"Đoạn minh họa.","raw_start":0,"raw_end":14,"reference_status":"valid","relevance_status":"not_evaluated","support_status":"not_evaluated"}
```

Validation: document/chunk/page/block tồn tại cùng source version; quote/span đối chiếu được, range hợp lệ. Không gộp tồn tại, relevance và support vào một bool grounded. Lỗi: `reference_not_found`, `page_out_of_range`, `quote_mismatch`, `source_version_mismatch`. Thiếu offsets giữ page/block mapping và báo mức provenance; thiếu source hoặc quote không hợp thức hóa evidence. Chưa đánh giá relevance/support ghi `not_evaluated`.

## 6. Embedding Metadata — đề xuất

Producer: Huy embedding provider; consumer: Đại vector adapter và Huy retrieval. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, model_id, model_revision, provider_version, index_version | str+ | R |
| dimension, max_input_tokens | int > 0 | R, runtime verified |
| normalized | bool | R |
| similarity_metric | `cosine`, `inner_product`, `l2` | R |
| device | `cpu`, `cuda` hoặc str+ | R |
| input_truncation | `reject`, `truncate_with_warning` | R |

Input mẫu: `{"operation":"get_embedding_metadata","model_id":"BAAI/bge-m3"}`.

Output mẫu metadata **test provider**, không phải BGE-M3 đã chạy:

```json
{"schema_version":"0.1.0","model_id":"deterministic-test-provider","model_revision":"fixture-only","provider_version":"fixture-only","index_version":"index-fixture","dimension":3,"max_input_tokens":32,"normalized":true,"similarity_metric":"cosine","device":"cpu","input_truncation":"reject"}
```

Validation: vector length khớp dimension; finite elements, model/config/index matching; normalization/metric xác minh rõ. BGE-M3 thực phải đo dimension và pin revision sau tải hợp lệ; không lấy chiều 3 của fixture cho production. Lỗi: `dimension_mismatch`, `index_model_mismatch`, `model_unavailable`, `input_too_long`, `resource_exhausted`. Thiếu metadata chặn indexing/search; không fill dimension từ phỏng đoán, không tạo vector ngẫu nhiên để báo embedding thực.

## 7. Retrieval Result — đề xuất

Producer: Huy retrieval service qua vector adapter của Đại; consumer: Huy context/generator và Đại search adapter. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, query_id | str+ | R |
| status | `ok`, `insufficient_context` | R |
| results | list[RetrievalHit] | R, có thể [] |
| warnings | list[str+] | O, [] |
| RetrievalHit.chunk_id, document_id, content | str+ | R |
| page_from, page_to, retrieval_rank | int > 0 | R |
| similarity_score | finite float | R; theo metric |
| evidence_ids | list[str+] | R |
| embedding_metadata | nhóm 6 | R |

Input mẫu: `{"query_id":"query-demo","query":"Câu hỏi minh họa?","document_ids":["doc-demo"],"concept_ids":[],"top_k":5}`.

Output mẫu thiếu context:

```json
{"schema_version":"0.1.0","query_id":"query-demo","status":"insufficient_context","results":[],"warnings":["no_authorized_source_match"]}
```

Validation: top_k dương trong giới hạn cấu hình; rank liên tục; filter/access scope do Đại áp dụng trước query; hits/source/version hợp lệ. Score không quy đổi tự động thành xác suất. Lỗi: `invalid_filter`, `index_unavailable`, `index_model_mismatch`, `source_not_found`. Không có hits trả empty+insufficient_context, không tạo fake evidence. Thiếu embedding metadata chặn query. Authorization không phải thuật toán do Huy tự thay thế.

## 8. AI Learning Candidate — đề xuất; phải thống nhất trước generator

Producer: Huy AI generator sau khi contract được thống nhất; consumer: Huy Quality Gate và Đại artifact/Quiz/mindmap adapters. Version đề xuất: 0.1.0. Không tạo Quiz Engine hoặc UI.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, artifact_id, artifact_version | str+ | R |
| artifact_type | `summary`, `flashcard`, `mcq`, `mindmap`, `practice` | R |
| concept_ids, knowledge_unit_ids, evidence_ids | list[str+] | R |
| payload | discriminated schema theo artifact_type | R |
| model_id, prompt_version, dataset_version, pipeline_version | str+ | R |
| status | Literal `candidate` | R |
| created_at | UTC ISO8601 | R |

Payload đề xuất: summary `{text:str+}`; flashcard `{front:str+,back:str+}`; MCQ `{question:str+,options:list[{id,text}],correct_option_id:str+,explanation:str+}` với option IDs unique và một đáp án có thật; mindmap `{nodes:[{id,label,concept_id,evidence_ids}],edges:[{source,target,relation,evidence_ids}]}` có node references hợp lệ; practice `{candidate_ids:list[str+]}` tham chiếu items đã chọn. Schema chi tiết và rubric cần Đại xác nhận trước code generation.

Input mẫu: `{"artifact_type":"flashcard","knowledge_unit_ids":["ku-demo"],"evidence_ids":["evidence-demo"]}`.

Output mẫu:

```json
{"schema_version":"0.1.0","artifact_id":"artifact-demo","artifact_version":"1","artifact_type":"flashcard","concept_ids":["concept-demo"],"knowledge_unit_ids":["ku-demo"],"evidence_ids":["evidence-demo"],"payload":{"front":"Câu hỏi minh họa?","back":"Đoạn minh họa."},"model_id":"fixture-only","prompt_version":"candidate-demo","dataset_version":"pilot-demo","pipeline_version":"0.1.0","status":"candidate","created_at":"2026-10-13T00:00:00Z"}
```

Validation: discriminated schema, source links, MCQ answer/explanation consistency, mindmap edge references; candidate chưa được phục vụ như accepted artifact. Lỗi: `invalid_candidate_schema`, `evidence_missing`, `unsupported_content`, `answer_inconsistent`. Thiếu source dừng generation hoặc giữ needs_review diagnostics ngoài candidate; không tự điền option/answer/evidence để đủ schema. Optional nội dung chưa chốt không sinh field lạ.

## 9. Quality Gate Result — đề xuất

Producer: Huy quality evaluator; consumer: Đại artifact persistence/serving và Huy reports. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, artifact_id, artifact_version, evaluator_version | str+ | R |
| validation_status | `accepted`, `rejected`, `needs_review` | R |
| grounding_score, completeness_score, consistency_score, coverage_score, uniqueness_score, format_validity_score | finite float [0,1] hoặc null | R, null khi not_evaluated |
| metric_statuses | dict[metric, `evaluated` hoặc `not_evaluated`] | R |
| overall_dqs | finite float [0,1] hoặc null | R |
| coverage_scope_id | str+ hoặc null | O, null |
| hard_failures, warnings, evidence_ids | list[str+] | R |
| validation_timestamp | UTC ISO8601 | R |

Input mẫu: `{"artifact_id":"artifact-demo","artifact_version":"1","coverage_scope_id":null}` cùng candidate/source context.

Output mẫu chưa đủ metric, không phải kết quả đánh giá:

```json
{"schema_version":"0.1.0","artifact_id":"artifact-demo","artifact_version":"1","evaluator_version":"quality-demo","validation_status":"needs_review","grounding_score":null,"completeness_score":null,"consistency_score":null,"coverage_score":null,"uniqueness_score":null,"format_validity_score":null,"metric_statuses":{"grounding":"not_evaluated","completeness":"not_evaluated","consistency":"not_evaluated","coverage":"not_evaluated","uniqueness":"not_evaluated","format_validity":"not_evaluated"},"overall_dqs":null,"coverage_scope_id":null,"hard_failures":[],"warnings":["metrics_not_evaluated"],"evidence_ids":["evidence-demo"],"validation_timestamp":"2026-10-13T00:00:00Z"}
```

Validation: score/status khớp; DQS đúng `0.25G+0.20C+0.20Consistency+0.15Coverage+0.10U+0.10F`; coverage có scope/reference list; hard failures không accepted, mọi metric chưa có không biến thành 0/1. Lỗi: `invalid_evaluation_context`, `evidence_not_found`, `metric_out_of_range`, `coverage_undefined`, `evaluator_unavailable`. Thiếu metric giữ null/not_evaluated và overall null; không renormalize trọng số ngầm. Acceptance threshold chưa chốt, cần development calibration. Schema/evidence là hard gates.

## 10. BKT Observation — đề xuất

Producer: Quiz Engine của Đại; consumer: BKT algorithm của Huy. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, observation_id, learner_id, question_id, primary_concept_id, parameter_version | str+ | R |
| is_correct | bool | R; đã chấm bởi Quiz Engine |
| observed_at | UTC ISO8601 | R |
| prior_mastery | finite float [0,1] hoặc null | O, null cho cold-start |
| parameters | {p_l0,p_t,p_s,p_g: finite float [0,1]} | R |

Input mẫu từ Quiz Engine:

```json
{"schema_version":"0.1.0","observation_id":"observation-demo","learner_id":"learner-pseudonym-demo","question_id":"question-demo","primary_concept_id":"concept-demo","parameter_version":"assumed-demo","is_correct":true,"observed_at":"2026-10-13T00:00:00Z","prior_mastery":0.4,"parameters":{"p_l0":0.4,"p_t":0.1,"p_s":0.1,"p_g":0.25}}
```

Output mẫu của bước validate/normalization: cùng object input đã hợp lệ; output thuật toán là nhóm 11. Observation ghi đúng/sai chưa chứng minh mastery hoặc hiệu quả học tập.

Validation: không PII, ranges hữu hạn, primary concept phù hợp question mapping; thứ tự thời gian/observation do Đại kiểm soát. Lỗi: `invalid_probability`, `question_concept_mismatch`, `parameter_version_missing`, `observation_out_of_order`. Prior thiếu dùng p_l0 rõ ràng; không infer đúng/sai từ raw answer trong AI module. Multi-concept đề xuất chỉ cập nhật concept chính, cần nhóm thống nhất. Đại giữ unique observation ID và transaction, tránh cập nhật lại khi request lặp.

## 11. Mastery Result — đề xuất

Producer: Huy BKT; consumer: Đại mastery persistence/analytics và Huy recommendation. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, observation_id, learner_id, concept_id, parameter_version, algorithm_version | str+ | R |
| prior_mastery, posterior_mastery, mastery_next, predicted_correct_probability | finite float [0,1] | R |
| mastery_category | `weak`, `medium`, `strong` | R; threshold config có version |
| threshold_version | str+ | R |
| observed_at | UTC ISO8601 | R |

Input mẫu: BKTObservation nhóm 10 cùng thresholds minh họa weak<0.5, medium<0.8, strong≥0.8 (giả định test, chưa calibrated).

Output mẫu là **giá trị tính toán mong đợi cho fixture**, chưa có BKT implementation:

```json
{"schema_version":"0.1.0","observation_id":"observation-demo","learner_id":"learner-pseudonym-demo","concept_id":"concept-demo","parameter_version":"assumed-demo","algorithm_version":"bkt-proposed","prior_mastery":0.4,"posterior_mastery":0.7058823529411765,"mastery_next":0.7352941176470589,"predicted_correct_probability":0.51,"mastery_category":"medium","threshold_version":"assumed-demo","observed_at":"2026-10-13T00:00:00Z"}
```

Validation: prediction dùng prior `p(1-s)+(1-p)g`; posterior theo đúng/sai, next thêm transition sau observation; thresholds có thứ tự. Lỗi: `zero_likelihood_observation`, `invalid_probability`, `invalid_thresholds`. Denominator 0 trả lỗi, không NaN hoặc mastery tùy ý. Thiếu parameter version dừng; cold-start lấy p_l0 như nhóm 10. Đại lưu result cùng answer trong transaction và xử lý observation lặp; hàm thuần không tự lưu database.

## 12. Recommendation Result — đề xuất

Producer: Huy recommendation; consumer: Đại practice/Quiz integration. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, learner_id, policy_version | str+ | R |
| requested_count, selected_count | int ≥ 0 | R |
| selected_question_ids, recommended_concept_ids | list[str+] | R |
| target_distribution | {weak,medium,strong: float [0,1]} | R; sum=1 |
| actual_distribution | object cùng keys float hoặc null | R, null khi selected_count=0 |
| seed | int ≥ 0 | R |
| status | `complete`, `insufficient_pool` | R |
| fallback_reasons | list[str+] | R |

Input mẫu: `{"learner_id":"learner-pseudonym-demo","requested_count":10,"question_pool":[],"mastery_by_concept":{},"seed":42}`.

Output mẫu pool trống:

```json
{"schema_version":"0.1.0","learner_id":"learner-pseudonym-demo","policy_version":"recommendation-demo","requested_count":10,"selected_count":0,"selected_question_ids":[],"recommended_concept_ids":[],"target_distribution":{"weak":0.6,"medium":0.3,"strong":0.1},"actual_distribution":null,"seed":42,"status":"insufficient_pool","fallback_reasons":["no_eligible_questions"]}
```

Validation: count bằng IDs unique, chỉ dùng eligible accepted questions; deterministic seed, rõ rounding/fallback; sum actual=1 khi chọn >0. Lỗi: `invalid_policy`, `invalid_pool_mapping`, `duplicate_question_id`. Thiếu lịch sử dùng cold-start có quy tắc công bố; pool thiếu trả partial/empty + fallback, không tạo câu giả hoặc tuyên bố luôn đạt 60/30/10. Không quản lý Quiz Session trong AI module.

## 13. Evaluation Summary — đề xuất

Producer: Huy benchmark runner; consumer: Huy reports và Đại quality dashboard adapter. Version đề xuất: 0.1.0.

| Field | Type | Required/default |
| --- | --- | --- |
| schema_version, experiment_id, dataset_version, split, baseline, pipeline_version, prompt_version, model_id | str+ | R |
| seed | int ≥ 0 | R |
| sample_count, candidate_count, accepted_count, rejected_count, needs_review_count | int ≥ 0 | R |
| metrics | dict[str, {status: evaluated/not_evaluated, value:float hoặc null, numerator:int/float hoặc null, denominator:int/float hoặc null, unit:str+, method:str+}] | R |
| raw_predictions_ref, labels_ref | str+ hoặc null | O, null khi chưa chạy |
| evaluation_status | `evaluated`, `not_evaluated` | R |
| errors, limitations | list[str+] | R |
| created_at | UTC ISO8601 | R |

Input mẫu: `{"experiment_id":"experiment-demo","dataset_version":"pilot-demo","split":"test","baseline":"edumind","seed":42,"run_inference":false}`.

Output mẫu chưa đánh giá:

```json
{"schema_version":"0.1.0","experiment_id":"experiment-demo","dataset_version":"pilot-demo","split":"test","baseline":"edumind","pipeline_version":"0.1.0","prompt_version":"not-run","model_id":"not-run","seed":42,"sample_count":0,"candidate_count":0,"accepted_count":0,"rejected_count":0,"needs_review_count":0,"metrics":{"groundedness":{"status":"not_evaluated","value":null,"numerator":null,"denominator":null,"unit":"fraction_of_candidates","method":"human_gold_rubric"}},"raw_predictions_ref":null,"labels_ref":null,"evaluation_status":"not_evaluated","errors":[],"limitations":["benchmark_not_executed"],"created_at":"2026-10-13T00:00:00Z"}
```

Validation: candidates bằng accepted+rejected+review khi gate đã đánh giá đủ; metric method/sample denominator rõ, denominator=0 là not_evaluated theo protocol; IDs/version truy được raw predictions và gold khi evaluated. Lỗi: `gold_labels_missing`, `split_leakage`, `inference_not_authorized`, `metric_undefined`, `predictions_missing`. Không có nhãn/inference/usage thì metric tương ứng null/not_evaluated; không công bố mục tiêu là kết quả. Lưu lỗi candidate và số bị loại, phân biệt human labels/automated judge/simulation. Cần chấp thuận ngân sách trước chạy API hàng loạt.

## Bổ sung: Dataset Manifest và Data Preparation Report — đã triển khai metadata thuần

Producer: Huy hoặc caller nhập metadata nghiên cứu; consumer: Huy dataset validator và adapter của Đại nếu cần. `DatasetManifest` và `DataPreparationReport` có schema version 0.1.0. `DatasetDocument` là object nằm trong manifest, kế thừa version của manifest, không có field schema_version riêng.

| DatasetDocument field | Type | Required/default |
| --- | --- | --- |
| document_id, title, source, sha256, language, domain, topic | str+; sha256 64 lowercase hex | R |
| author, publisher, license, permission_evidence | str+ hoặc null | O, null |
| permission_status | `unverified`, `permitted`, `restricted` | O, unverified |
| local_reference, storage_reference | str+ hoặc null | O, nhưng ít nhất một phải có |
| page_count | strict int > 0 hoặc null | O, null |
| processing_status | `pending`, `parsed`, `failed`, `needs_ocr` | O, pending |
| dataset_split | `unassigned`, `development`, `test` | O, unassigned |
| parser_version | str+ hoặc null | O, null |
| quality_flags | tuple[str+] | O, [] |

| DatasetManifest field | Type | Required/default |
| --- | --- | --- |
| schema_version | Literal `0.1.0` | O, 0.1.0 |
| dataset_version | str+ | R |
| documents | tuple[DatasetDocument] | O, [] |
| split_seed, split_method | strict int≥0 hoặc null; str+ hoặc null | O, null; có cả hai hoặc không có |

Validation: document IDs unique; `permitted` cần `license` hoặc `permission_evidence`; ghi license không tự đổi unverified thành permitted. Schema không diễn giải nội dung license hoặc chứng minh quyền hợp pháp. Duplicate hashes được giữ để report, không schema reject. Hash giống giữa development/test thành issue `split_hash_leakage`, severity error. Không phát hiện near duplicates hoặc tự thực hiện split.

Input tối thiểu chưa thu thập dữ liệu:

```json
{"schema_version":"0.1.0","dataset_version":"pilot-not-collected","documents":[]}
```

Output thực tế mong đợi từ `validate_dataset_manifest` cho manifest rỗng, không phải báo cáo dataset thật:

```json
{"schema_version":"0.1.0","dataset_version":"pilot-not-collected","evaluation_status":"not_evaluated","statistics":{"total_documents":0,"documents_with_known_page_count":0,"documents_missing_page_count":0,"total_known_pages":0,"processing_status_counts":{"pending":0,"parsed":0,"failed":0,"needs_ocr":0},"permission_status_counts":{"unverified":0,"permitted":0,"restricted":0},"split_counts":{"unassigned":0,"development":0,"test":0},"attempted_documents":0,"parsed_documents":0,"parse_success_rate":null},"duplicate_hashes":[],"split_hash_leakage":[],"issues":[]}
```

`DataPreparationReport` fields đều required ngoài schema version default: dataset_version:str+, evaluation_status (`not_evaluated` nếu manifest rỗng; `evaluated` nếu có metadata), statistics:DatasetStatistics, duplicate_hashes:tuple[DuplicateHashGroup], split_hash_leakage:tuple[SplitHashLeakage], issues:tuple[ValidationIssue]. `evaluated` ở đây chỉ là metadata đã được hàm thống kê, không xác nhận dataset đạt chất lượng.

Statistics: mọi count strict nonnegative int; `parse_success_rate` float [0,1] hoặc null = parsed/(parsed+failed+needs_ocr), pending không là attempt. Mẫu số 0 là null. `total_known_pages` chỉ cộng page_count đã biết trên mọi manifest entry, kể cả entry trùng hash; không là unique-page count. Status/split counts có đủ enum keys.

DuplicateHashGroup `{sha256,document_ids}`; SplitHashLeakage `{sha256,development_document_ids,test_document_ids}`; ValidationIssue `{code,severity,document_ids,message}`. Code đã có: `duplicate_hash`, `rights_unverified`, `rights_restricted`, `missing_page_count`, `split_hash_leakage`; severity `warning` hoặc `error`.

Thiếu trường mandatory/ID trùng/reference thiếu/permission permitted không có bằng chứng/split seed-method lệch/hash sai/schema version sai: `pydantic.ValidationError`. File manifest không tồn tại hoặc lỗi đọc: exception filesystem được propagate, không báo thành công. Page count chưa biết/rights chưa xác minh tạo warnings; restricted tạo error. Validator không mở PDF, tính checksum bytes, parse trang, gọi AI, lưu database hoặc sửa quyền/split. Khi thêm nguồn thực cần xác minh rights, checksum và metadata riêng trước dùng nghiên cứu.

## Cách tích hợp và version changes

1. Đại nhận PDF → kiểm tra quyền/upload → lưu nguồn → tạo job/document ID → cấp bytes/path và DocumentReference.
2. Huy parser → clean → chunk → extract → evidence validation. Bước hiện tại mới có models/Protocol; engine được triển khai tiếp.
3. Đại lưu các outputs qua repository/transaction và chuyển ParserError/validation diagnostics sang job status; Huy không tạo endpoint/migration.
4. Huy embedding/retrieval/Quality Gate trả models; Đại cấp pgvector adapter, access filters và chỉ phục vụ artifacts đã đạt gate.
5. Đại Quiz Engine chấm observation; Huy tính mastery/recommendation; Đại lưu idempotently và hiển thị.

Đề xuất chính sách version: consumer từ chối schema version không hỗ trợ; thêm field optional vẫn cần adapter release vì model hiện tại `extra=forbid`; rename/type/required/default semantics thay đổi phải review là breaking. Huy đưa schema diff và sample fixtures, Đại xác nhận adapter/migration trước release, giữ nguồn/version cũ để tái lập. Chưa tự áp dụng một version negotiation hay cơ chế migration sản phẩm.
