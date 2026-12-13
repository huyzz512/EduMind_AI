# Handover 08 — Audit, offline regression và đề xuất

Ngày 13/12/2026 (Asia/Saigon). Baseline `d7fcb5a5515ce49b43fdc86dcf2b59f5ef4f01fe`,
branch `main`, working tree sạch khi bắt đầu. Mốc trước: `410761a`.
Phạm vi được phép: audit, fixture offline, kiểm thử, proposal và tài liệu Huy.
Không thay runtime, production schema, gate/DQS/BKT, serving hay phần của Đại.

## Implementation plan và ranh giới phê duyệt

1. Audit tài liệu bắt buộc, implementation và baseline offline.
2. P0: deterministic replay Summary collision, relation extraction/binding và
   requested/resolved model; patch Summary ở dạng diff, chỉ thực thi trong test
   module cô lập. Lỗi cần thay semantics/contract giữ chờ duyệt.
3. Sidecar/model identity/concept registry: schema proposal riêng, lifecycle,
   migration/cache isolation và acceptance; không đăng ký vào runtime.
4. Model migration, OCR/formula, guidance, human review/V1 DQS và benchmark:
   kế hoạch nghiên cứu, dữ liệu còn thiếu và paid smoke budget để duyệt.
5. Full offline regression, rà soát diff/phạm vi, release proposal và handover Đại.

## Evidence và giới hạn ban đầu

Đã đọc INTEGRATION_CONTRACT, HANDOVER_07_REVIEW/CONTRACT_PROPOSAL/BENCHMARK_PLAN,
readme_dai/README và 03/04/06. HANDOVER_07_REVIEW là lịch sử: Mindmap dedupe theo
label được Đại sửa ở checkout hiện hành; không xem mô tả lỗi cũ là regression mới.
readme_dai/06 ghi vòng mới nhất 408 offline/3 skipped, backend 256, frontend 110;
411/252/108 là mốc lịch sử. Chỉ AI suite được tự chạy lại trong vòng này.

Không có ba artifact local được yêu cầu: `output/reports/EduMind_Web_Review_2026-12-12.json`,
`output/pdf/EduMind_AI_Tai_lieu_test_CSDL.pdf`, `tmp/review-audit/live-functions.json`.
Không xác minh hash/job IDs/timing/live outputs từ các file này. Giữ thông tin
người bàn giao dưới nhãn **reported baseline**, không gọi là phép đo mới.

Baseline thực chạy: **408 passed, 3 deselected**, 9.26 s; Python 3.13.12,
Pydantic 2.14.1, PyMuPDF 1.28.2, pytest 9.1.1. JUnit cục bộ:
`tmp/handover-08/baseline.xml`. Không paid inference/model download.

## Executive summary

- Đã audit cả ba P0, thêm 59 passing offline checks và 3 strict xfail acceptance
  cases. Full suite: **467 passed, 3 deselected, 3 xfailed** (5.92 s), không failure.
  Xfail là lỗi còn tồn tại, không phải sửa thành công. 3 deselected là real API/model.
- Summary collision và alias/snapshot lineage crash được tái hiện deterministic.
  Summary có diff producer đã kiểm thử cô lập, chưa áp dụng. Mindmap có replay
  explicit canonical relation đi hết preparation→generation→gate với injected critic.
- Phát hiện thêm upstream relation thiếu kiểm endpoint/evidence/chiều; artifact_id
  V2 không phải execution fingerprint đầy đủ; alias cache không nhận biết revision
  đổi. Các điểm này có test/code evidence, chưa sửa schema/thuật toán để che lỗi.
- Cấu hình local main/learning/review trên đĩa hiện là gpt-6.1-sol, khác reported
  snapshot pin. Process thực/account access chưa xác minh. Defaults vẫn GPT-4o mini.
- Đã chuẩn bị sidecar schemas, requested/resolved/registry/annotation proposals,
  model migration, OCR/guidance/V1 DQS rubric, 10–30 PDF benchmark, paid smoke ≤36
  requests/$1.00 đề nghị và release/integration handover. Không chạy paid smoke.
- Chưa đo model quality/latency/cost/acceptance rate, relation recall trên corpus,
  OCR CER/formula accuracy, human agreement, guidance quality hoặc BKT calibration.
  Thiếu local live artifacts và human gold; không tạo dữ liệu thay thế giả.

## Implementation status matrix

Status trong bảng chỉ phạm vi ghi rõ, không dùng test pass để gọi feature production-ready.

| Task | Priority | Current status | Root cause | Proposed solution | Implementation | Test result | Dependency | Next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Repository/baseline | P0 | VERIFIED | tài liệu có nhiều mốc lịch sử | freeze d7fcb5a | audit only | 408 baseline; 467 final pass | none | review pack |
| Summary local ID collision | P0 | FAILED / PROPOSED | independent chapter IDs nối nguyên | sc1 namespace + refs đồng bộ | diff chưa apply | current repro + isolated diff tests pass | Huy duyệt identity; Đại cache consumer | approve patch+cache revision |
| Explicit relation omitted | P0 | FAILED / PROPOSED | prompt không bảo đảm relation coverage; live raw thiếu | local endpoint extraction + resolver | runtime chưa đổi | fact-only→no_explicit_relations; canonical fixture accepted | original report/source khi có quyền | duyệt extractor contract; đối chiếu live |
| Relation endpoint/evidence/direction | P0 | FAILED | unit content exact không validate triple | registry membership + directed entailment | chưa triển khai | 3 strict xfails | contract/rubric approval | sửa upstream sau duyệt |
| Requested/resolved identity | P0 | FAILED / PROPOSED | một field dùng hai meanings | preparation/lineage V3 + approved binding | design vectors only | alias crash/pin pass/mismatch/cache tested | Đại persistence/cache negotiation | approve architecture |
| Model routing/migration | P1 | VERIFIED / PROPOSED | local/default khác; reasoning gpt-6 không gửi | exact capability matrix + candidate evaluation | không đổi config | transport mocks; official docs | account/budget/human gold | duyệt smoke và evaluation |
| Page/quiz/concept sidecars | P2 | DRAFT | strict extra=forbid | versioned independent envelopes | structural schema only | JSON syntax/ref checks; old contracts retained | Đại DTO/ACL/persistence | review semantic validators |
| OCR/page/formula | P3 | NOT_EVALUATED | chưa engine/gold evaluator | candidate+gold+CER/formula plan | research design | CER count semantics fixture; OCR chưa chạy | corpus rights, engine approval | annotate pilot |
| Guidance/distractors | P3 | NOT_EVALUATED | static hints, chưa semantic/human rubric | rubric+leakage/per-option review | design fixtures only | H07 public boundary retained; no new semantic eval | human gold + serializers Đại | review rubric |
| Concept registry/BKT isolation | P4 | VERIFIED / PROPOSED | label-only normalize không tách sense | versioned registry/crosswalk | registry chưa triển khai | ambiguous alias + ID history simulation pass | sense annotations; Đại history migration review | approve registry design |
| Human annotation integration | P5 | VERIFIED / DRAFT | adapter có, gold/labels thiếu | fingerprint/revision manifest + crosswalk | tested existing adapter; no labels | verified note stays uncertain | Huy gold, Đại permission-scoped export | collect real annotations |
| V1 DQS explanation | P5 | VERIFIED | completed reviewer vẫn uncertain | export component diagnostics + rubric | gate không đổi | partial/evaluated/null and bad quote pass | live per-component report missing | inspect approved export |
| 10–30 PDF benchmark | P5 | DRAFT / NOT_EVALUATED | chưa corpus/gold | stratified paired protocol | no experiment | no research results | rights/annotators/Product SLO | approve study |
| Original local artifacts | P0 context | BLOCKED | không có ở checkout | Đại cấp sanitized/authorized evidence | không tái tạo fake raw | unavailable | Đại | bổ sung để audit live jobs |
| Production rollout/release | all | PROPOSED | cần approvals theo brief | phased release + rollback | không release/commit/push | offline only | Huy/Đại/Product approvals | approve scopes separately |

## Technical deliverables và kết quả thực

Danh sách file mới (không sửa tracked files cũ):

| Files | Nội dung |
| --- | --- |
| `ai_core/tests/test_handover_08_p0.py` | current producer, isolated proposal, provenance/roundtrip, relation/lineage/cache tests |
| `ai_core/tests/test_handover_08_evaluation.py` | read-only V1 adapters, null DQS, registry/BKT, design vectors |
| `ai_core/tests/fixtures/handover_08/{README.md,p0_cases.json,identity_design_cases.json,research_cases.json}` | tự biên soạn; loại fixture/design và quyền ghi rõ |
| `docs/ai/HANDOVER_08_{REVIEW,P0_PROPOSALS,CONTRACT_PROPOSAL,MODEL_MIGRATION,RESEARCH_PLAN,INTEGRATION_HANDOVER}.md` | audit, typed specs, study/release/integration instructions |
| `docs/ai/proposals/handover_08/summary_claim_namespace.patch` | unified diff chưa apply, git apply --check pass |
| `docs/ai/proposals/handover_08/sidecars.schema.json` | JSON Schema structural draft, không runtime |
| `docs/ai/proposals/handover_08/verification_results.json` | kết quả lấy từ JUnit và source hashes, không private payload |

| Check | Actual result | Giới hạn |
| --- | --- | --- |
| Baseline offline | 408 passed / 3 deselected, 9.26 s | tự chạy, khác historical 411 live |
| P0 initial pack | 28 passed / 3 xfailed, 0.68 s | sau đó thêm identity validation và routing cases |
| Evaluation pack | 26 passed, 1.04 s | 14 là executable design vectors, không production resolver |
| Final complete offline suite | **467 passed / 3 deselected / 3 xfailed, 5.92 s** | 33 P0 pass + 26 evaluation pass + 408 baseline; 3 relation gaps |
| pip check | No broken requirements found | môi trường local hiện hành |
| Patch applicability | git apply --check pass | không apply runtime |
| Draft files | JSON syntax/local $refs/required field structure checked | chưa dùng full JSON Schema validator/provider validation |
| Diff review | tracked runtime/production schemas/backend/frontend không có diff | chỉ new files Huy; không commit/push |

Command từ `ai_core/` (venv hiện có; không cài/tải dependency/model):

```powershell
$env:EDUMIND_RUN_REAL_OPENAI='0'
$env:EDUMIND_RUN_REAL_BGE='0'
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
../.venv/Scripts/python.exe -m pytest tests -q -m 'not real_api and not real_model' -p no:cacheprovider --junitxml=../tmp/handover-08/final.xml
../.venv/Scripts/python.exe -m pytest tests/test_handover_08_p0.py tests/test_handover_08_evaluation.py -q -p no:cacheprovider
../.venv/Scripts/python.exe -m pip check
```

Từ root: `git apply --check docs/ai/proposals/handover_08/summary_claim_namespace.patch`.
JUnit `tmp/handover-08/` là local ignored artifact; safe summary được giữ trong pack.
Test mocks chặn socket tại test mới; không real model/account access được suy ra.
Existing integration adapter tests trong full suite chạy offline, không chạy lại
browser/live DB/backend/frontend suites đã được Đại báo cáo nếu không có regression.

Breaking-change assessment: pack này không đổi runtime. Summary diff đổi opaque ID
semantics/artifact hashes nên cần cache-policy revision dù wire schema không đổi.
Preparation V3 là versioned breaking contract; sidecar 0.2 draft độc lập nhưng
producer/consumer opt-in bắt buộc. Extractor relation/resolver/reviewers là thay đổi
thuật toán/prompt, chưa được duyệt. Không hạ thresholds để tăng acceptance.

## Quyết định và bàn giao

Chi tiết [P0 proposals](HANDOVER_08_P0_PROPOSALS.md),
[contracts](HANDOVER_08_CONTRACT_PROPOSAL.md),
[model/money plan](HANDOVER_08_MODEL_MIGRATION.md),
[research methodology](HANDOVER_08_RESEARCH_PLAN.md) và
[integration/release](HANDOVER_08_INTEGRATION_HANDOVER.md).

Cần duyệt riêng: (1) Summary producer+cache identity; (2) extraction/resolver/directed
relation validation; (3) requested/resolved V3; (4) sidecars/registry/evaluators;
(5) corpus/human annotation/ngân sách smoke. Theo **mục 17.15 trong yêu cầu người
dùng**, thay đổi ảnh hưởng thuật toán/schema/provider/chính sách phải có proposal
và phê duyệt trước implementation/rollout. Vì vậy patch/runtime mới vẫn chưa áp dụng.
Đây là ranh giới yêu cầu của người dùng, không phải một thất bại auto-approval.
