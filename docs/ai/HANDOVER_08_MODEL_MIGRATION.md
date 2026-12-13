# Model compatibility và migration — proposal, chưa rollout

Đối chiếu code/config ngày **13/12/2026, Asia/Saigon**. Không gọi paid inference,
không gọi account API, không thay provider/default/serving. Các thông số công bố
dưới đây là documentation verification, không phải kết quả đo EduMind.

## Cấu hình thực thấy trên checkout

| Nguồn | Main / learning | Fast / extraction | Review | Embedding |
| --- | --- | --- | --- | --- |
| Core default/config, V2 default_profiles | gpt-4o-mini | gpt-4o-mini | gpt-4o-mini | AIConfig khai báo BAAI/bge-m3 |
| Backend code default | gpt-4o-mini | llm_fast_model=null → llm_model | gpt-4o-mini | disabled; revision=null |
| backend/.env.example | gpt-4o-mini | gpt-4o-mini | gpt-4o-mini | disabled |
| .env.docker.example | gpt-4o-mini | fallback main | gpt-4o-mini | real_model, BGE revision pin |
| Local backend/.env và .env.docker (chỉ đọc allowlist model) | **gpt-6.1-sol** | không có override fast trong file, fallback main | **gpt-6.1-sol** | real_model; `5617a9f61b028005a4858fdac845db406aefb181` |

Không in/chép secrets. Cấu hình trên đĩa không chứng minh process đang chạy đã
reload, env overrides, account access, model revision thực trả về hoặc model weights
sẵn sàng. Snapshot pin GPT-4o mini trong báo cáo Đại là **reported historical config**,
không phải cấu hình local vừa đọc. Runtime live chưa kiểm tra theo giới hạn offline.

Code `OpenAIProvider.generate` dùng `POST /v1/responses`, strict JSON schema,
store=false. Reasoning chỉ gửi với prefix o1/o3/o4/gpt-5 và loại `-chat-`;
gpt-4o/gpt-4.1/gpt-6.* đều không gửi reasoning. Vì vậy reasoning_effort ở profile
gpt-6.1-sol hiện **không được truyền**; không coi cấu hình profile là evidence mức
reasoning thực dùng. Đề nghị capability table exact model ID/version sau duyệt,
không mở rộng prefix mù. Preflight token counter là ước lượng UTF-8, không phải
billed token counter; provider usage mới dùng để tính chi phí.

## Compatibility matrix

Giá USD/1M text tokens Standard input/output, context ngắn, không tools/caching.
Latency và acceptance ở mọi hàng đều `null/not_evaluated`: không có run mới/corpus gold.
Access ở mọi hàng là `unverified`: chưa kiểm tài khoản. Báo cáo Đại nói GPT-4o mini
đã dùng thật, nhưng raw report không có ở checkout nên không nâng thành xác minh mới.

| Model IDs | Vai trò | Structured Outputs công bố / schema EduMind | Reasoning công bố / adapter | Account access | Latency | Cost input/output | Accepted rate | Lineage compatibility |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-4o-mini; gpt-4o-mini-2024-07-18 | default/historical baseline | supported / mock+reported live, chưa đo mới | không gửi / phù hợp code hiện tại | unverified | null | 0.15 / 0.60 | null | pin equality pass offline; alias→snapshot fail offline |
| gpt-4.1-mini; gpt-4.1-mini-2025-04-14 | historical alternative, không chọn kế nhiệm dài hạn | supported / not_evaluated | no reasoning step / không gửi | unverified | null | 0.40 / 1.60 | null | chưa chạy; cùng rủi ro alias |
| gpt-6.1-sol | cấu hình local trên đĩa; comparator có điều kiện | supported / not_evaluated | low..max / adapter bỏ reasoning | unverified | null | 2.00 / 10.00 | null | resolved response unverified |
| gpt-6-luna | candidate fast/main theo chi phí và lịch thay thế | supported / not_evaluated | none..max / adapter bỏ reasoning | unverified | null | 0.10 / 0.50 | null | cần approved requested/resolved binding |
| gpt-6.1-terra | candidate main/review khi Luna không đạt rubric | supported / not_evaluated | none..max / adapter bỏ reasoning | unverified | null | 1.00 / 5.00 | null | cần binding, chưa đo |
| BAAI/bge-m3 @ revision trên | embedding | not_applicable | not_applicable | local weights unverified | null | null (chưa đo compute) | null | metadata revision/dimension/mode phải khớp index |

Capability/giá lấy từ các trang model chính thức đã mở:
[GPT-4o mini](https://developers.openai.com/api/docs/models/gpt-4o-mini),
[GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini),
[GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol),
[GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna),
[GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra).
Không suy account entitlement từ model catalog hoặc `.env`.

## Deprecation đã xác minh

Trang [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations)
ghi **14/01/2027** cho cả `gpt-4o-mini`, `gpt-4o-mini-2024-07-18`,
`gpt-4.1-mini`, `gpt-4.1-mini-2025-04-14`; notice 14/10/2026; replacement công bố
là `gpt-6-luna`. Đây là nghỉ model API; không phải tuyên bố endpoint Responses
hay Chat Completions ngừng toàn bộ. EduMind gọi Responses nên những request dùng
các ID này nằm trong phạm vi ảnh hưởng. Không nhầm model audio/realtime cùng prefix.
Snapshot pin không kéo dài thời hạn model. Cần kiểm lại thông báo chính thức ngay
trước canary; rollback về model đã shutdown không phải phương án khả dụng.

## Cấu hình kế nhiệm đề nghị và các bước

Candidate A: Luna cho extraction/main và review, đo từng role riêng. Candidate B:
Luna extraction + Terra main/review nếu paired evaluation cho thấy lợi ích đáp ứng
chi phí. Sol hiện có trong local config chỉ là comparator; không tự thay nó bằng
candidate A/B. Đây là giả thuyết routing, không kết luận model đạt chất lượng.

1. Freeze source corpus/permissions/split, source+prediction fingerprints, schemas,
   prompt/gate versions và model resolution policy. Phê duyệt proposal P0 trước
   đánh giá live luồng nhiều chương/relation.
2. Offline: project từng response schema qua `openai_json_schema`; kiểm parser
   từ chối unknown fields, IDs invalid, refusals, incomplete output, 400/429/timeouts,
   alias mismatch, mixed batches và context budget. Không gọi token endpoint để test.
3. Account access: sau phê duyệt riêng, read-only list/retrieve models chỉ chứng minh
   discovery; request strict-schema thật mới xác nhận endpoint/schema trên account.
4. Paid smoke giới hạn ở dưới; tiếp theo human-gold paired benchmark. Đổi model có
   thể thay extraction labels/coverage, relation direction, claim paraphrase, refusal
   và reviewer strictness. Schema pass không chứng minh semantic correctness.
   [Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)
   vẫn yêu cầu xử lý refusal/incomplete và business validation ngoài JSON schema.
5. Release model config đề nghị `model-policy/2026-12-candidate1` sau acceptance;
   Core package version tách khỏi runtime contract. Không đổi BKT/gate thresholds.
6. Đại triển khai staging/feature flag theo release được duyệt. Cache partition theo
   preparation execution fingerprint, resolved model, prompt, reasoning parameters,
   reviewer/policy version; không reuse alias cache cũ như thể đã đo revision mới.
7. Rollback bằng config snapshot + cache namespace trước đó khi model còn khả dụng;
   giữ run history. Sau 14/01 không quay về legacy: dùng candidate fallback đã được
   đo/duyệt hoặc giữ `needs_review`/tạm ngừng generation, không bypass gate.

Đề xuất mốc phối hợp (không tạo lịch/tự triển khai): duyệt contract trước 20/12/2026,
offline+account/schema smoke trước 27/12, human pilot/canary trước 07/01/2027,
quyết định release trước 10/01 để có buffer. Trễ gold/approval thì báo chưa sẵn sàng.

Acceptance migration đề nghị: toàn bộ invariants offline pass; ba known gaps relation
phải đóng trước release relation; zero malformed/stale/cross-owner accepted artifact,
zero wrong-direction accepted edge trên adjudicated safety set; human correctness/
grounding không giảm trong paired evaluation ở độ bất định đã báo; báo failures,
uncertain và denominator đầy đủ. Target cost/latency SLO phải được Product duyệt
trước test; hiện `null`, nên chưa đủ điều kiện production. Không lấy acceptance rate
cao hơn làm tiêu chí duy nhất. Cache isolation và rollback rehearsal thuộc acceptance.

## Paid smoke-test đề nghị — chưa được phép chạy

Model IDs: `gpt-4o-mini-2024-07-18` (baseline nếu account còn access), `gpt-6-luna`,
`gpt-6.1-terra`. Không dùng paid call để tự đoán snapshot mới. Không thay default;
runner riêng và manifest requested/resolved. Corpus: text synthetic trong H08,
thêm nguồn không-relation và case Unicode của H07; không gửi PDF riêng của Đại.

Mỗi model tối đa **12 physical requests**, tổng **36**, retry=0, revision loop off:
1 schema smoke + 2 extraction (relation/no-relation) + 3 Summary (2 map + 1 reduce)
+ 1 Mindmap + 1 Flashcard + 1 MCQ + 3 review calls (tối đa một số artifact, không
coi là full quality evaluation của toàn bộ batch). Không QA/retrieval/BGE trong smoke.
Nếu P0 chưa được duyệt triển khai thì chỉ chạy isolated experimental branch/harness
đã được duyệt; baseline collision được ghi failure, không retry tới khi accepted.

Budget mỗi request input ≤8,000 tokens theo tokenizer đã được kiểm tra, output
cap=8,192 gồm reasoning nếu có; mỗi model ≤96,000 input + 98,304 output tokens.
Tổng ≤288,000 input + 294,912 output. Local UTF-8 estimate không phải hard billing
cap: runner phải có tokenizer đã duyệt, physical-call cap và project budget; khi
usage thiếu hoặc preflight không đáng tin thì dừng trước call kế tiếp.

Tính trần theo giá Standard ở trên, không ưu đãi cache: baseline $0.0733824,
Luna $0.058752, Terra $0.58752; tổng **$0.7196544**. Đề nghị cost ceiling **$1.00**,
chỉ Standard/context ngắn, không regional/tool premiums. Nếu giá/tier khác hoặc
ước tính worst-case call tiếp theo vượt phần còn lại, dừng và xin ngân sách mới.
Đây là dự toán, chi phí thực tế hiện **null**, số API calls thực hiện **0**.

Dừng khi auth/access/billing/unknown resolved model, source revision mismatch,
incomplete/refusal không có kết quả, unsupported schema, privacy leak, unexpected
retry, hết request/token/money budget. Ghi các failure vào denominator, không retry
ngoài plan. `store=false`; không PII/gold/private key trong prompt; answer/rationale
và responses nếu cần audit chỉ lưu private ignored directory có ACL/retention đã
duyệt, không Git. Expected outcomes: xác nhận transport/schema/lineage và tái hiện
P0; **không chứng minh research quality hoặc readiness**. Không đổi config phục vụ
nên smoke không có rollout để rollback; dừng runner và giữ namespace riêng.
