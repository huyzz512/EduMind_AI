# Bàn giao Đại và release proposal

Ngày 13/12/2026. Huy cung cấp **offline research pack**, chưa cung cấp một bản Core
đã sửa toàn bộ P0 để đưa vào production. Commit nền `d7fcb5a`; không commit/push/release.

## Dữ liệu và contract bàn giao

| Deliverable | Version/status | Đại có thể làm gì |
| --- | --- | --- |
| tests + p0_cases.json | handover-08-v1 / fixture_test | chạy offline, so expected errors; không coi là real outputs |
| Summary diff | sc1 / PROPOSED, chưa apply | review opaque IDs, JSON storage, cache salt/revision và annotation binding |
| Extraction relation design | relation-extraction/0.1.0-draft | review local→canonical resolver boundary, diagnostics reason mapping |
| Requested/resolved design | preparation/3.0.0-draft; model-binding/0.1.0-draft | review persistence/cache keys, API negotiation, run→unit linkage |
| Sidecar structural schema | page-measurement,quiz-guidance,concept-bindings / 0.2.0-draft | review DTO/storage/ACL/lifecycle; chưa nhập production |
| Registry/annotation | concept-registry, human-annotation-manifest / 0.1.0-draft | review registry snapshots/crosswalk/history isolation/export |
| Research vectors | design_example_not_runtime | dùng review acceptance spec, không import như human gold |
| verification_results.json | offline evidence summary | kiểm counts/source hashes với local JUnit |

Đường dẫn chính: `ai_core/tests/fixtures/handover_08/`, hai test H08 trong
`ai_core/tests/`, sáu tài liệu `docs/ai/HANDOVER_08_*.md`,
`docs/ai/proposals/handover_08/{summary_claim_namespace.patch,sidecars.schema.json,verification_results.json}`.
Production contracts giữ `0.1.0` và `2.0.0`. Không chạy export-schemas vào
`ai_core/schemas/` để thay bằng draft.

## Integration instructions

1. Chạy lệnh offline trong [review](HANDOVER_08_REVIEW.md); expected final baseline
   của pack là 467 pass/3 real tests deselected/3 known relation xfail. XFAIL không
   phải acceptance để rollout. Nếu XPASS xảy ra, kiểm tra source/fixture rồi cập nhật
   record; không đổi strict=False để bỏ qua drift.
2. Review diff bằng `git apply --check` và đọc hunks; **chưa apply** khi chưa duyệt
   identity policy. Isolated test đã kiểm reduce refs/roundtrip/provenance. Không
   chép chỉ phần claim rename rồi bỏ ChapterSummary hoặc reduce references.
3. Trước runtime release, Huy hoàn thiện producer/validators đúng approval; Đại
   thêm riêng consumer/persistence/cache migration thuộc phạm vi mình. Không buộc
   backend tạo semantic relations hoặc suy correctness để vượt Core gate.
4. Mỗi opt-in contract cần exact version negotiation, immutable source/artifact/
   preparation fingerprints, owner scope và feature flag mặc định off. Parent
   payload strict giữ nguyên. Missing sidecar→not_evaluated, không fabricate fields.
5. Staging tests sau approval: revision đổi/source bị xóa/khác owner, cache hit/miss,
   retry idempotency, stale annotation, unsupported version, pre-submit privacy,
   post-grade permission, two same-label distinct IDs, true lineage mismatch và
   batch mixed revisions. Không dùng deploy để thử nghiệm paid model ngầm.

## Dependencies cần từ Đại / Product

| Dependency | Dữ liệu/quyết định cần | Mục đích |
| --- | --- | --- |
| Live P0 evidence | sanitized report và extraction type/reject counts; original PDF chỉ khi có quyền; hash/job references giữ nguyên | phân biệt provider bỏ relation với validator loại relation, audit live V1 components |
| Serving config | xác nhận process env/requested model hiện dùng, profile/reasoning/version | .env local đang Sol, reported baseline pin GPT-4o mini khác; không tự sửa config |
| Revision/export | original prediction fingerprint, target/source revision, family, owner-scoped permission, gold crosswalk | human annotation không gán sai V1/V2 hoặc prediction mới |
| Cache/storage | giới hạn claim-ID length, JSON serialization, immutable artifact revision, versioned cache namespace | Summary sc1 IDs dài, V3 request/execution key tách biệt |
| Guidance boundary | server-grade receipt, allowlist serializer, ACL source handles, post-submit feedback policy | không lộ key/rationale trước submit |
| Product/research | approved latency/cost SLO, annotation budget, corpus permissions, pilot/release criteria | chưa đủ dữ liệu để gọi production-ready |

Không yêu cầu frontend/DB/API changes được tự triển khai trong pack Huy này. Dedupe
Mindmap theo node ID giữ nguyên; document_outline của Đại là cấu trúc bố cục,
không thay semantic knowledge map. SM-2, PDF.js, SSE và UI backlog thuộc Đại/Product.

## Release proposal và rollback

| Release đề nghị | Scope | Migration | Risk/acceptance | Rollback |
| --- | --- | --- | --- | --- |
| `ai-core 0.1.1-research.1` (research pack tag, chưa tạo) | tests/docs/draft schemas/unapplied patch | không DB/runtime | không coi xfail hoặc fixture scores là model quality | bỏ research files/tag, runtime không đổi |
| `ai-core 0.1.1` (conditional P0-S) | Summary producer sc1 sau duyệt | new generation policy/cache salt; old artifacts giữ nguyên | refs đầy đủ, invalid local/duplicate ID reject, ID size review; human annotations không rebind | revert producer/policy, dùng namespace cũ nếu artifact còn đúng revision |
| `ai-core 0.2.0-rc.1` (conditional P0-R/M) | approved relation extraction/resolver + lineage V3 route | opt-in V3 alongside V2, explicit adapters and immutable execution identity | close 3 relation xfails; alias legitimate match + true mismatch reject; no mixed batch/cache provenance | disable new route/namespace; old route only on verified compatible config; no fake model metadata |
| sidecars pilot riêng, chưa chọn final schema versions | approved page/guidance/registry evaluators | independent storage+feature flags, no parent mutation | human-gold validation; source/ACL/null/privacy invariants | disable individual sidecar; retain audit history |
| `model-policy/2026-12-candidate1` | candidate routing after offline+approved paid/human eval | invalidate per resolved model/prompt/policy; old model deprecation constraint | account+strict-schema+quality+SLO acceptance | measured fallback còn được hỗ trợ; legacy không rollback sau shutdown |

Package version khác contract/pipeline/prompt/registry/evaluator revisions; không
đổi tất cả cùng một số. Những version ở bảng là đề nghị, chưa ghi vào pyproject,
Git tag, schema snapshots, config hay deployment.

Release gate: Huy+Đại ký contract/identity; mọi new invariant có positive/negative
fixtures; no unintended production diff; human research claims có gold và uncertainty;
budget/account approvals tách khỏi release approval; staging/rollback review trước
rollout. Không public draft/nonaccepted artifacts hoặc private answers/rationale.

Nội dung chưa production-ready: toàn bộ sidecars mới, sense resolver, directed
relation verifier, preparation V3, OCR/formula/semantic guidance evaluators, new
model routing và benchmark. Paid smoke chỉ là proposal ≤36 physical calls,
ceiling $1.00 trong [model migration](HANDOVER_08_MODEL_MIGRATION.md), **0 calls đã chạy**.
