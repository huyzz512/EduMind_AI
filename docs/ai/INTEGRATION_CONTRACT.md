# AI integration contract — bàn giao kỹ thuật 16/10/2026

Schema và implementation hiện tại của Phan Nhật Huy. Đây là Python/JSON contract;
Phạm Quốc Đại cần review mapping API/database trước khi tích hợp sản phẩm.
Nguồn chính xác của types, required/default, enum và constraints là Pydantic code
và 30 [JSON Schemas](../../ai_core/schemas/). Các payload dưới đây được sinh từ
pipeline fixture thật và được kiểm tra lại bằng model khi chạy test.

## Quy ước chung

- Schema envelope hiện tại dùng `0.1.0`; các model con theo envelope. Package,
  dataset, pipeline, parser, cleaner, chunker, tokenizer, prompt, model revision,
  threshold và BKT parameter version là các loại version riêng.
- `additionalProperties=false`: từ chối field lạ. Đừng silently bỏ field hoặc
  ép schema version khác. Rename/type/required/default semantics là breaking;
  thêm field optional cũng cần phối hợp release vì consumer có thể forbid extra.
- JSON arrays tương ứng Python tuple; IDs là chuỗi không rỗng. Count/index strict
  integer không nhận bool. Probability/DQS hữu hạn [0,1]; similarity không phải
  probability. Timestamps có timezone, output runtime dùng UTC.
- Trang one-based; offsets half-open theo Python character, không phải UTF-8 byte.
  Raw và cleaned text riêng. Mapping unknown không được diễn giải như exact quote.
- `DocumentInput` ghi nhận quyết định quyền của caller; nó không tự xác minh bản
  quyền hoặc authorization. Caller cấp PDF bytes/local Path tách khỏi JSON.
  Không gửi API key, learner PII hoặc URL có token trong contract/prompt/log.
- `fixture_test`, `simulated_test`, `real_model_experiment`,
  `human_annotated_evaluation` không tương đương. Artifact/provider dùng
  `real_model` cho nguồn inference; benchmark envelope dùng tên experiment.
- Evidence tồn tại chỉ chứng minh reference; relevance/support là trạng thái riêng.
  Paraphrase chưa có evaluator giữ uncertain. Chỉ phục vụ học liệu qua gate accepted;
  default thresholds hiện vẫn uncalibrated.

## 12 contract bắt buộc

Mỗi schema liên kết ghi đầy đủ types, required fields, defaults, rules; example
liên kết là payload JSON fixture có thể parse trực tiếp bằng model cùng tên.

| Contract | Purpose; producer → consumer | Fields bắt buộc chính | Schema / payload |
| --- | --- | --- | --- |
| DocumentInput | Quyết định quyền và source reference; adapter Đại → PDFPipeline.run_input | reference; permission_status default unverified; permitted cần permission_evidence | [schema](../../ai_core/schemas/DocumentInput.schema.json), [example](../../ai_core/schemas/examples/DocumentInput.example.json) |
| ParsedDocument | Raw text/trang/block; parser Huy → cleaner và persistence Đại | document_id, sha256, dataset_version, pipeline_version, parser_version, created_at, processing_config, page_count, pages, status | [schema](../../ai_core/schemas/ParsedDocument.schema.json), [example](../../ai_core/schemas/examples/ParsedDocument.example.json) |
| SourceChunk | Text và nguồn bất biến; chunker Huy → extraction/vector adapter | chunk_id, document_id, text, page_from, page_to, source_block_ids; phiên bản/token/hash theo schema | [schema](../../ai_core/schemas/SourceChunk.schema.json), [example](../../ai_core/schemas/examples/SourceChunk.example.json) |
| KnowledgeUnit | Concept/definition/fact/relation/procedure; extraction Huy → generator/persistence | knowledge_unit_id, concept_id, concept_name, unit_type, content, topic, difficulty, evidence_ids, source_chunk_ids, document_id, extraction_model, prompt_version, validation_status | [schema](../../ai_core/schemas/KnowledgeUnit.schema.json), [example](../../ai_core/schemas/examples/KnowledgeUnit.example.json) |
| EvidenceReference | Quote và mức kiểm chứng; linker Huy → extraction/RAG/gate/Đại | evidence_id, document_id, source_chunk_id, quote, page_from, page_to, chunk_start, chunk_end | [schema](../../ai_core/schemas/EvidenceReference.schema.json), [example](../../ai_core/schemas/examples/EvidenceReference.example.json) |
| RetrievalResult | Ranked chunks có model identity; retrieval Huy → context/UI adapter | query_id, query, status, embedding_metadata, latency_ms; results default empty | [schema](../../ai_core/schemas/RetrievalResult.schema.json), [example](../../ai_core/schemas/examples/RetrievalResult.example.json) |
| LearningContentCandidate | Học liệu chưa được duyệt; generator Huy → gate/persistence | artifact_id, artifact_type, payload, concept_ids, knowledge_unit_ids, evidence_ids, lineage | [schema](../../ai_core/schemas/LearningContentCandidate.schema.json), [example](../../ai_core/schemas/examples/LearningContentCandidate.example.json) |
| QualityGateResult | Quyết định và bằng chứng đánh giá; gate Huy → persistence/serving Đại | artifact_id, validation_status, dqs, component_scores, validation_timestamp, threshold_version; null dqs khi chưa đo đủ | [schema](../../ai_core/schemas/QualityGateResult.schema.json), [example](../../ai_core/schemas/examples/QualityGateResult.example.json) |
| BKTObservation | Quan sát quiz đã xác thực; Quiz Engine Đại → BKT Huy | observation_id, learner_id, question_id, primary_concept_id, is_correct, observed_at | [schema](../../ai_core/schemas/BKTObservation.schema.json), [example](../../ai_core/schemas/examples/BKTObservation.example.json) |
| BKTMasteryResult | Bayes update; BKT Huy → transaction/mastery UI Đại | observation_id, learner_id, concept_id, prior_mastery, posterior_mastery, mastery_next, predicted_correct_probability, mastery_category, parameter_version, threshold_version, observed_at | [schema](../../ai_core/schemas/BKTMasteryResult.schema.json), [example](../../ai_core/schemas/examples/BKTMasteryResult.example.json) |
| RecommendationResult | Chọn câu đã accepted; recommendation Huy → quiz setup Đại | learner_id, requested_count, selected_question_ids, selected_concept_ids, requested_distribution, requested_counts, actual_counts, actual_distribution, fallback_reasons, status, seed, policy_version, threshold_version | [schema](../../ai_core/schemas/RecommendationResult.schema.json), [example](../../ai_core/schemas/examples/RecommendationResult.example.json) |
| AIError | Lỗi có stage và khả năng retry; services Huy → job/error mapping Đại | code, message, stage; retryable có default | [schema](../../ai_core/schemas/AIError.schema.json), [example](../../ai_core/schemas/examples/AIError.example.json) |

## Validation và error cases

1. **DocumentInput / ParsedDocument:** thiếu quyền → `permission_not_verified`;
   bytes/hash/page/password/PDF sai → `ParserError.code` gồm empty_input,
   invalid_pdf, encrypted_pdf, too_large, page_limit, io_error, hash_mismatch,
   dependency_unavailable, ocr_unavailable. Permission permitted không có evidence
   là schema error. PDF scan hiện chỉ được phát hiện; OCR engine chưa có.
   Parsed pages liên tục, one-based, block offsets khớp nguyên văn raw page.
2. **SourceChunk:** text usable, page range đúng, block IDs unique; exact spans không
   overlap, độ dài và range khớp chunk. Token count/hash được tính/đối chiếu; stable
   IDs gắn source/config/version. whitespace-v1 là word budget; không phải tokenizer
   Gemini/BGE. Layout/heading là heuristic có warnings.
3. **KnowledgeUnit:** relation cần relation object, procedure cần steps. Evidence IDs
   có thật, cùng document/chunks; unit invalid không dùng cho generation. Alias mơ
   hồ giữ needs_review. `unknown_evidence_id`, `knowledge_chunk_mismatch`,
   `unsupported_knowledge_claim` và `uncertain_knowledge_claim` là diagnostics.
4. **EvidenceReference:** quote đúng chunk offsets, source spans và page range;
   forged quote/document/page/version bị từ chối bởi EvidenceReferenceValidator.
   Provider offset sai chỉ được realign khi quote verbatim xuất hiện đúng một lần
   trong chunk; quote lặp hoặc không tồn tại vẫn bị từ chối.
   `valid_reference` không tự chuyển thành `supported_claim`.
5. **RetrievalResult / RAGContext:** ranks liên tục, IDs unique, metadata model khớp;
   caller cung cấp allowed_document_ids, service lấy giao scope và kiểm tra lại hit.
   Empty/unauthorized/over-budget → insufficient_context. Không tự tạo answer.
6. **Candidate:** discriminator summary/flashcard/mcq/mindmap/practice_question.
   Payload/candidate concept và evidence IDs khớp; MCQ options unique, đúng một
   correct_option_id; mindmap edges trỏ node có thật. Generator giữ candidate status;
   unknown knowledge/concept/evidence IDs, khác mode/dataset/pipeline bị chặn.
7. **QualityGateResult:** hard schema/evidence/confirmed contradiction không accepted.
   Grounding/consistency/semantic duplicate uncertain → needs_review. DQS đúng sáu
   trọng số 0.25/0.20/0.20/0.15/0.10/0.10 và chỉ có khi đủ thành phần. Coverage
   có scope/reference concepts. DataQualityReport giữ cả rejects và denominator.
8. **BKTObservation / Result:** probability hữu hạn [0,1], bool observation strict.
   Mẫu số zero → ImpossibleObservationError. Simulation từ chối observation ID trùng,
   thời gian đảo và recorded prior lệch history. Runtime BKTService không giữ DB;
   Đại phải đảm bảo transaction/idempotency. Multi-concept MVP cập nhật primary only.
9. **RecommendationResult:** chỉ dùng accepted question pool; IDs không lặp.
   Hamilton rounding, seed và fallback có actual counts/distribution. Empty selection
   → distribution null. Không có pool đủ → insufficient_pool, không fake câu.
10. **AIError:** AICoreError.error serialize thành JSON an toàn; parser có envelope lỗi
    riêng qua ParserError; Pydantic ValidationError cho schema; OSError cho filesystem.
    CLI chuyển lỗi thành code/stage an toàn. Không log raw exceptions/provider bodies.
    Network/auth/billing/model/timeout/retry errors được Gemini adapter phân loại.

## Điểm gọi Python dành cho Đại

- `PDFPipeline.run_input(bytes_or_path, document_input=DocumentInput(...))` →
  PDFPipelineResult(parsed_document, cleaned_document, chunks).
- `KnowledgeExtractionService(provider).extract(chunks, permission_status=..., topic=...)`
  → ExtractionResult. Filter unit.valid; review source/support trước phục vụ.
- `RetrievalService(embedding, vector_store).index_chunks(...)` và
  `SourceAwareRAGService(...).retrieve(query, allowed_document_ids=...)` → RAGContext.
- `SummaryGenerator`, `FlashcardGenerator`, `MCQGenerator`, `MindmapDataGenerator`,
  `PracticeQuestionGenerator`: generate(validated_units, context, evidence=...).
- `QualityGateService.evaluate_set(...)` → DataQualityReport; lưu candidate và result
  riêng. Serving layer lấy status accepted theo evaluator/threshold version.
- `BKTService.update(observation, prior_mastery=current_mastery)` → BKTMasteryResult.
- `RecommendationService.recommend(request, approved_pool, mastery_by_concept)` →
  RecommendationResult.
- `BenchmarkRunner.run(...)` dành cho nghiên cứu; không thay online request handler.

## Vector adapter và transaction

Đại triển khai VectorStoreProtocol trong `retrieval/store.py`: add_embeddings,
search_similar, delete_embeddings. Metadata phải giữ model ID/revision/fingerprint,
dimension, normalization, metric và mode. Filters document/concept là intersection;
empty scope trả zero hits. Validate finite/nonzero vectors và dimension. Local store
là implementation phát triển, không phải database sản phẩm. Persistence/index
schema/migration/tenant permissions và save/load backup của pgvector thuộc Đại.

Answer, observation uniqueness và mastery update phải atomic. Khi retry job, dùng
document hash + pipeline/model/prompt/version để tránh tạo artifacts lặp hoặc trộn
nguồn cũ. Worker quản lý timeout/concurrency, RAM và checkpoint. Không giữ transaction
database mở xuyên suốt paid inference. Caller quyết định retry theo lỗi và ngân sách.

## Huy bàn giao / Đại tiếp nhận

| Huy bàn giao | Đại cần thực hiện |
| --- | --- |
| AI Python package, service/protocol interfaces, algorithms | REST API/worker orchestration và resource policy |
| 30 JSON/Pydantic schemas, 12 validated fixture examples | Schema/API mapping review, PostgreSQL/pgvector adapter và migrations |
| Source references, validation outputs, typed candidates | Lưu nguồn/candidate/report, status và job/error mapping |
| BKT/recommendation thuần, parameter/policy versions | Quiz interaction, atomic transaction, idempotency và mastery storage |
| CLI, metrics, benchmark, research protocol/reports | Frontend display, Mindmap UI, dashboard và product analytics |
| Explicit source scope và provider settings | Authentication/authorization, permitted storage materialization, secret management |
| Test suites và opt-in smoke commands | Deployment/monitoring và staging integration tests |

Re-export generated contracts with:

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core export-schemas --output ai_core/schemas --with-examples
```

Bản examples là developer_fixture; recommendation/BKT dùng simulated learner.
Không báo kết quả này là research gold hoặc kết quả real Gemini/BGE.
