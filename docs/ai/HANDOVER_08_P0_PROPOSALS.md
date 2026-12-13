# P0 — nguyên nhân, patch và ranh giới phê duyệt

Trạng thái **PROPOSED**, ngày 13/12/2026. Runtime tham chiếu `d7fcb5a`.
Fixtures: [p0_cases.json](../../ai_core/tests/fixtures/handover_08/p0_cases.json).
Tests: [test_handover_08_p0.py](../../ai_core/tests/test_handover_08_p0.py).
Các kết luận về hành vi hiện tại có test; phương án mới không được gọi là production implementation.

## P0-S — claim ID của Summary

Trong `v2/generation.py::TaskSpecificGenerator._summary`, mỗi `_ChapterDraft`
được sinh bởi một request độc lập. Prompt không cấp namespace; `_ChapterDraft`
không kiểm unique trong response. Producer nối `draft.claims` nguyên trạng, tạo
`ChapterSummary.claim_ids` từ local IDs, rồi kiểm uniqueness toàn bộ. Hai chương
cùng trả `c1` làm fail **trước reduce**. Retry có thể tạo cùng local IDs; một lượt
accepted không khắc phục thiết kế. `Artifact.check_claim_links` có guard độc lập.

Patch cụ thể: [summary_claim_namespace.patch](proposals/handover_08/summary_claim_namespace.patch).
Diff chưa áp dụng; test đọc đúng unified diff, đối chiếu context với mã hiện tại,
thực thi một bản module trong bộ nhớ. Không monkeypatch class runtime của các test khác.

Thiết kế đề nghị:

1. Parse draft qua Pydantic như cũ; blank, non-string IDs vẫn invalid.
2. Trùng local ID **trong một chương** → `duplicate_claim_id`; không đánh số lại
   để hợp thức hóa hai đối tượng vốn cùng identity.
3. Tạo `sc1:` + UTF-8 hex của JSON array canonical:
   `[preparation.cache_key, chapter_name, sorted(source_chunk_ids), local_claim_id]`.
   JSON giữ ranh giới các phần, hex không cắt ngắn; ánh xạ injective của tuple này.
   Không dùng nối chuỗi delimiter mơ hồ hay namespace theo thứ tự vòng lặp.
4. Dựng Claim mới bằng constructor; text/evidence_ids giữ nguyên. Chapter references
   được lấy từ chính các Claim mới; reduce nhận cùng chapter/claim collection.
5. Giữ uniqueness toàn cục và Artifact validator; không thay gate hoặc reduce schema.

Không có claim-ID refs bên trong EvidenceReference/SourceSpan: evidence IDs, quote,
hash, chunk/page/raw offsets không được rename. Producer không sửa claim ID bằng
search/replace trong text. Reduce chỉ trả title/outline/display_content, không tạo
claim collection mới. Critic vẫn phải kiểm tra display text như hiện tại.

Acceptance đã chạy trên diff: 2 và 4 chương trùng c1/c2, IDs giống prefix, refs
chapter/claim, reduce input, provenance, round-trip GenerationOutput/Artifact,
reorder input chunks, intra-chapter duplicate và invalid local IDs. Fixture critic
chỉ xác nhận luồng gate; **không đo Summary factual correctness**.

Tác động: wire fields/contract `2.0.0` không đổi nhưng giá trị IDs/artifact hash
thay đổi. IDs dài hơn; Đại cần xác nhận consumers không giới hạn/truncate opaque
claim IDs. Không rewrite artifact/annotation đã lưu. Khi duyệt triển khai cần bump
generation-policy/cache salt (đề nghị `summary-identity-sc1` và prompt/profile
revision riêng), tạo artifact revision mới và rebind reviews; diff này chỉ là
patch producer, **chưa bao gồm rollout/cache migration**. Vì identity semantics
thay đổi, yêu cầu phê duyệt theo mục 17.15 của brief trước áp dụng runtime.

## P0-R — relation từ extraction đến Mindmap

Luồng đang chạy:

`SourceChunk → ExtractionPromptBuilder → ExtractionPayload/KnowledgeDraft →`
`ConceptNormalizer(concept_name) → KnowledgeUnitValidator → KnowledgePreparer → _mindmap`.

Quan sát source:

- Prompt `knowledge-extraction-v5-openai`: tối đa 8 units; ưu tiên claim hữu ích,
  yêu cầu relation chỉ khi source nói rõ hai concept, nhưng không bắt bao phủ tất
  cả explicit relations. Clause procedure/fact có thể gây cách hiểu thiên về fact;
  đây là **giả thuyết prompt**, chưa đo trên model.
- Structured schema dùng `ConceptRelationship.subject_concept_id/object_concept_id`
  ngay tại provider draft. Input chỉ có sources/topic, không có canonical registry.
- Normalizer chỉ xử lý `concept_name`; `relation=draft.relation` được copy nguyên.
  Validator kiểm support của **unit.content**, không chứng minh triple có đúng
  endpoints/chiều. Relation evidence default rỗng; output chỉ kiểm subset, rỗng
  vẫn thỏa subset. Chưa có registry membership guard.
- Preparation giữ units `valid`, không giữ đầy đủ rejected drafts/reasons trong
  PreparationOutput. Vì thiếu live artifacts, chưa xác định live relation bị bỏ
  ngay khi sinh hay ở validation. Không được kết luận đã replay nguyên API response.
- `_mindmap` đúng khi báo `no_explicit_relations`; nó kiểm generated triple có trong
  prepared relations. Guard này chặn generated edge đảo chiều với preparation đúng,
  nhưng không thể sửa triple sai đã được extractor đánh dấu valid.

Kết quả synthetic kiểm thử (mỗi scenario là một replay riêng):

| Scenario | Definition | Fact | Relation emitted | Relation retained | Reject/reason hiện tại |
| --- | ---: | ---: | ---: | ---: | --- |
| Explicit canonical | 2 | 0 | 1 | 1 | 0; Mindmap accepted **với injected critic** |
| Relation sentence xuất thành fact | 2 | 1 | 0 | 0 | Mindmap `no_explicit_relations`, không gọi generator |
| Nguồn thật sự chỉ có definitions | 2 | 0 | 0 | 0 | `no_explicit_relations` |
| Unit evidence rỗng | 2 | 0 | 1 | null | Payload bị `invalid_structured_output`, không có preparation |
| Quote giả | 2 | 0 | 1 | 0 | `invalid_evidence_quote`; unit invalid không vào preparation |
| Endpoint unknown / relation evidence rỗng / triple đảo | 2 | 0 | 1 | 1 | **Known gap**: upstream vẫn valid, 3 strict xfails |

Không cộng các scenario đối nghịch thành success rate. Relation precision/recall
trên corpus thật = `null/not_evaluated`; không có corpus có gold trong lượt này.

Đề nghị contract extraction riêng `relation-extraction/0.1.0-draft` trước implementation:

| Field | Required/type | Rule |
| --- | --- | --- |
| contract_version | literal | version trên, additionalProperties=false |
| source_revision_sha256, batch_id | SHA256, ID | bind immutable source + request |
| concepts | array | local_id, source_name, mention_evidence_ids (min1), sense_hint nullable |
| relations | array | local_relation_id, subject_local_id, predicate_text, object_local_id, evidence_ids (min1), direction=`subject_to_object` |
| extraction_status | enum | completed / insufficient_evidence; empty relations là kết quả hợp lệ |

Producer LLM chỉ tạo **local references và mentions**, không tự invent canonical
ID. Core resolver hai pha: resolve concept mentions against registry/version và
raw evidence; sau đó resolve endpoints bằng local→canonical map. Ambiguous/unresolved
giữ needs_review, không merge theo label. Endpoint phải tồn tại trong registry
được cấp scope; relation evidence thuộc unit, source cùng revision; verifier riêng
kiểm entailment của triple có chiều với quoted sentence. Co-occurrence, negation,
"có thể tham chiếu", quan hệ đối xứng và cross-page phải có rubric riêng. Không
đảo canonical direction để tăng matching; predicate normalization giữ semantics.

Projection sang KnowledgeUnit hiện hành chỉ sau khi binding/verification thành công.
Draft này không thêm field vào strict KnowledgeDraft đang chạy. Cần versioned prompt,
provider schema và evaluator; đây là thay đổi extraction/validation nên chờ duyệt.
Không tự chuyển mọi fact thành relation, không suy semantic edge ở backend.

Thêm diagnostic sidecar đề nghị: số draft theo type, valid/review/rejected counts,
safe reason counts (unknown_endpoint, ambiguous_sense, no_relation_evidence,
unsupported_direction, foreign_source, invalid_quote), prompt/model/run identity.
Không export private raw responses. Đại chỉ lưu/render status sau contract review.

## P0-M — requested/resolved và reproducibility

`OpenAIProvider._parse_response` ghi model từ response (fallback config khi thiếu);
extraction dùng metadata.model cho KnowledgeUnit.extraction_model. Preparer kiểm
identity.extraction_model==profile.model trước request; `PreparationOutput` lại đòi
unit.extraction_model==identity.extraction_model. Alias hợp lệ trả snapshot khác
chuỗi gây `Extraction lineage mismatch`; strict validation đúng với schema hiện tại.

`PreparationIdentity.cache_key` chỉ có một model string. Snapshot pin tách cache
khi config đổi; alias cache hit không quan sát provider revision mới và không gọi
provider. Test xác nhận cả hai. Không giả vờ cache đã có resolved isolation.
Metadata hiện không phân biệt model thực trả về với fallback requested khi thiếu;
thiết kế mới phải giữ `resolved=null/unverified` cho trường hợp thiếu, không bịa model.

Đề nghị envelope mới **preparation/3.0.0-draft**, không thêm optional fields vào V2.
Pipeline đang literal `2.0.0`; version mới cần route negotiation, không copy field
contract_version rồi hy vọng consumer cũ đọc được.

| Thành phần | Fields/rules đề nghị |
| --- | --- |
| ModelRequestIdentity | provider=`openai`, endpoint=`responses`, requested_model, role, prompt_revision, capability_policy_version, resolution_policy_version, generation_parameters_sha256 |
| ApprovedModelBinding | requested_model, allowed_resolved_models (nonempty unique), provider/endpoint, policy_version, verification_source, verified_at/timezone, expires_at/timezone; exact allowlist, không prefix match |
| ModelExecutionIdentity | run_id, request_identity_sha256, requested_model, resolved_model nullable, resolution_status=verified/unverified/mismatch, response_id nullable, observed_at/timezone, usage nullable; resolved lấy response thật |
| PreparedUnitV3 | KnowledgeUnit hiện hành + extraction_run_id + content_sha256; unit.extraction_model bằng execution.resolved_model, không thay bằng alias |
| PreparationV3 | source/chunk hashes + versions + registry/normalizer revision + request key + execution fingerprint + all batch run bindings; không trộn revisions trong một preparation |
| ArtifactLineageV3 | preparation execution fingerprint, generation/review run IDs, claim namespace version, content fingerprint, artifact revision, rubric/gate versions |

Lifecycle đề nghị:

1. Request intent key hash canonical JSON của source/config/requested model và
   approved resolution binding. Đây là **lookup intent**, chưa phải execution identity.
2. Từng response phải có resolved ID trong allowlist đã duyệt; exact pin cũng so
   equality. Thiếu metadata, mismatched family/snapshot hoặc batch đổi revision →
   fail closed/quarantine, không persist `ready` và không tự mở rộng allowlist.
3. Execution fingerprint hash request intent + resolved IDs + run-to-unit mapping
   + content/evidence hashes + registry/prompt/policy versions. Không hash latency,
   response ID hay timestamp vào content identity; lưu chúng trong run provenance.
4. Cache lookup chỉ tái sử dụng execution đã verified và còn khớp approved binding.
   Một binding mới/expiry không tự có hiệu lực cho cache cũ. Alias không chứng minh
   "snapshot đang active" khi offline: cần refresh đã được phép, hoặc dùng exact
   snapshot nếu provider cung cấp. Không dùng paid call ngầm để resolve alias.
5. Khi revision đổi: namespace cache/index/artifact mới; không sửa historical run.
   Re-extract/re-generate có consent/budget; annotations fingerprint cũ không chuyển
   sang prediction mới. Rollback đọc version cũ qua consumer cũ và policy đã duyệt.

Fixture hiện có: alias/snapshot mismatch hợp lệ, pin match, true mismatch, đổi
synthetic revision, pin cache isolation và alias stale-cache characterization.
Fixture **thiết kế** model binding/crosswalk ở
[identity_design_cases.json](../../ai_core/tests/fixtures/handover_08/identity_design_cases.json);
chưa có runtime resolver V3 hoặc migration adapter. Việc chấp nhận alias có policy,
batch-mixed reject và cache V3 cần implementation sau duyệt.

Tác động bổ sung: `_artifact` V2 hash doc/kind/payload/claims/pipeline, không hash
model/prompt/source_document_hash. Do đó artifact_id hiện không phải execution
fingerprint đầy đủ. Backend `generation_context_hash` có preparation/config guards
riêng; không đồng nhất hai loại identity. Proposal V3 tách content ID khỏi revision
và execution lineage; không đổi artifact IDs lịch sử hoặc gán reviews theo label.

Các quyết định cần duyệt: namespace sc1 + cache salt; extraction DTO/resolver/
directed-relation verifier; preparation/lineage V3 + approved binding lifecycle.
Mỗi mục là thay đổi riêng, có thể duyệt riêng. Không có hành động release/rollout
hoặc thay default/provider được thực hiện từ tài liệu này.
