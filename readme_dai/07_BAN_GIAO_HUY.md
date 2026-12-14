# 07 · Bàn giao Phan Nhật Huy — Data & AI / Research Lead

[Mục lục](README.md) · Đối chiếu mới nhất **14/12/2026** · [Kết quả thật](06_KIEM_THU_VA_XU_LY_SU_CO.md).

## Cập nhật phần Đại đã xử lý — hiệu suất MCQ

- Đã sửa routing review V1, cache/review identity theo model + prompt, chọn unit gốc làm mục tiêu và công khai scope unit thay vì nhận là bao phủ PDF.
- Đã thêm dừng sau 3 lượt không tăng câu hợp lệ; thống kê rejected/needs_review/trùng/nguồn thiếu riêng. Giữ consent, manual stop, model và cap hiện hữu.
- Backend283/frontend121/types/build pass; Core467pass/3skip/3xfail, không sửa Core.
- Smoke thật chưa chứng minh accepted rate tăng: một scoped candidate needs_review, một lượt khác provider_incomplete. [Báo cáo](../output/reports/MCQ_Efficiency_Fix_2026-12-14.json). Phần Huy còn lại là worksheet/extraction/rubric/grounding-consistency, relation P0, summary namespace và output/provider research theo prompt phía dưới.

## Kết luận tiếp nhận Handover 08

**Chưa tích hợp AI production hoàn tất.** Commit Huy `1e02753` (13/12, Huy) bổ sung offline tests/fixtures, đánh giá và proposal; không áp dụng runtime patch. Đã đọc `docs/ai/HANDOVER_08_{INTEGRATION_HANDOVER,REVIEW,P0_PROPOSALS,CONTRACT_PROPOSAL,MODEL_MIGRATION,RESEARCH_PLAN}.md`. Summary namespace patch trong `docs/ai/proposals/handover_08/` vẫn là đề xuất, `_summary()` runtime còn gom claims chưa namespace. Ba test relation unknown_endpoint/empty_relation_evidence/reversed_extraction vẫn XFAIL. Core hiện467pass/3skip/3xfail, không đồng nghĩa các P0 đã sửa.

Đại đã tích hợp adapter và sửa phạm vi web/backend: NUL-safe TEXT/JSONB giữ nguyên nguồn/hash/offset; FTS đọc đúng chunk mã hóa; Mindmap mở theo nhóm tối đa6nhánh; prompt phân biệt claim ID/alias; lỗi Pydantic có mã tiếng Việt an toàn. Không sửa file trong `ai_core/`, không áp dụng draft sidecar hoặc đổi gate/BKT.

## Prompt gửi Huy — vòng 14/12/2026

Sao chép khối dưới đây; các phần lịch sử H07 phía sau chỉ dùng đối chiếu.

---

Bạn là **Phan Nhật Huy — Data & AI / Research Lead**. Đại đã đọc và tiếp nhận pack08 tại `1e02753`, chạy Core467pass/3skip/3xfail, backend266pass, frontend113pass/types/build và API thật bằng tài khoản người dùng cho phép. Pack08 hiện là offline evidence/proposals, chưa phải runtime AI hoàn tất. Hãy đọc `docs/ai/INTEGRATION_CONTRACT.md`, toàn bộ `HANDOVER_08_*` và báo cáo metadata `output/reports/Multiplication_Live_Test_2026-12-14.json`.

Nguồn được người dùng chọn: `phieu_hoc_phep_nhan_tieu_hoc_3_trang.pdf`, SHA256 `05f3b4f12b0f85c39a0d671fcab67212a1ba2fb48b6af109947546aa02aedd49`, document `0242d91d56e44b5ba68eb6ad1131e75b`. Sau sửa persistence ở backend:3trang/9chunk, preparation `abef59c2175d48fc9a970735365cf1f6` có8validunits/8evidence. Không cần sửa PDF hay xóa ký tự nguồn. Cấu hình phục vụ thực tế đang pin **gpt-4o-mini-2024-07-18**, không phải model Sol ghi trong tài liệu nghiên cứu; snapshot pin chỉ là workaround alias/resolved lineage.

1. **Sửa liên kết claim khi tạo nhiều mục tại producer.** Flashcard5 ban đầu `b20fd1676f334f648c9a29975bcf2c54` lỗi; chẩn đoán Core `_flashcards → _artifact` ném Pydantic “Every claim must be used and every claim link must exist”. Đại đã làm rõ transport: `chunk_id=c1,c2` là alias nguồn, `claim_id=claim_1,...` là ID claim, item phải tham chiếu claim thực có và mọi claim phải được dùng. Sau đó MCQ5 `b95cdbed0a394200b325e9969579225f` vẫn lỗi `generation_claim_links_invalid`; Flashcard5 `dade403d6bff44eea9b452688ba2ede7` completed nhưng **0accepted/5missing**, lý do public claim_unsupported/grounding_below_threshold/quality_review_required (review_required5 là số mục, không phải5artifact accepted). Tạo từng mục `084a3a2a2f844644aa2126ad5d7c4acd` và `4f854fb0c11240cca0af134b075f4b17` đã accepted1. Viết fixture batch5/10 với dangling/unreferenced/duplicate IDs và mapping evidence đúng; sửa nơi sinh và cross-reference, không bỏ validator/gate hoặc tự xác nhận entailment từ chunk ID.
2. **Bổ sung diagnostics thất bại MCQ và chất lượng batch.** Job `ace9dc80fd594abebfebaabfadfbe23f` completed0/5 nhưng không có candidate decisions/reasons; nghi ứng viên bị bỏ trước gate do claim links. Cần reason codes an toàn và candidate-level accounting để phân biệt parse/contract/grounding/gate, không xuất raw input/đáp án trước submit. Đối chiếu V1 trên cùng nguồn: summary/flash needs_review, MCQ unsupported_answer_claim, Mindmap node_concept_mismatch/edge_not_grounded; nêu phần đo thiếu, không gán DQS giả.
3. **Chuyển P0 H08 từ đề xuất thành code có nghiệm thu trong phạm vi Huy.** Summary namespace/cross-reference qua nhiều chương chưa được vá; file này gặp context budget trước summary nên không kết luận đã tái hiện hay đã hết duplicate_claim_id. Ba relation XFAIL phải thành acceptance pass: endpoint canonical có trong preparation, evidence quan hệ tồn tại, chiều chủ thể/đích đúng. Không tự dựng cạnh từ co-occurrence, không đổi thresholds. requested/resolved model identity cần kế hoạch contract version/compatibility trước implementation; đừng đổi metadata thành model giả để qua lineage.
4. **Đánh giá đặc thù bài tập và hướng dẫn sư phạm.** Trang3 có bảng “nối phép nhân với kết quả”: 3×6 gần24,4×6 gần18 là lựa chọn ghép **chưa giải**, không phải phương trình nguồn sai. Có quy ước nhóm/thừa số trong ví dụ cần người chuyên môn xác minh, không tự tạo human gold. QA có nguồn đã accepted; câu ngoài nguồn abstain đúng. Reader explain còn ngắn, Socratic trả thiếu evidence, nên chưa thể gọi guidance hoàn tất. Bàn giao fixtures/rubric/distractor reasoning có provenance, OCR/CER/formula/sense/human benchmark ghi rõ measured/not_evaluated; confidence thiếu giữ null.
5. **Phối hợp scope/budget, tách đúng chủ sở hữu.** Full-scope summary/mindmap bị context_budget_exceeded ở cận byte3000 khi đóng gói8units+evidence. Đại giữ hard budget và chịu trách nhiệm thiết kế UI/API chọn scope/topic hoặc phân chương minh bạch cùng consent/cache identity. Huy bàn giao yêu cầu scope/evidence/lineage và acceptance để không diễn đạt summary một phần thành toàn bộ tài liệu. Không chuyển backlog web/SM-2/cloud notes/SSE/PDF.js cho Huy.

6. **Thẻ accepted nhưng đáp án không trả lời câu hỏi.** Người dùng tái hiện ở artifact `64e821e509ce497eb50b20827b8d7328`: front và back cùng là yêu cầu tự đặt bài toán7×4; `6b380539274b469596ae191a038f4119` hỏi bảng nhân là gì nhưng back chỉ lặp tiêu đề. Đại đã thêm admission deterministic ở backend, bỏ cache thẻ lặp, lọc legacy trên UI và làm rõ prompt; không sửa Core gate/status cũ hay tự điền lời giải. Fresh Flashcard `52f97b6664584688b3facafeac4de595` accepted với hai mặt khác nhau. Huy cần fixture đánh giá worksheet instruction/unanswered exercise/headings-as-answer và question-answer relevance trong extraction/semantic review; không coi việc hai mặt khác chuỗi là bằng chứng câu trả lời đúng. Quiz tự động phía web đã lấy đề mụcPDF thật; request test đầu200 nhưng missing quality components nên chưa công bố. Phần AI cần nêu thành phần nào chưa đánh giá và dữ liệu/adapter nào còn thiếu, không gán score giả. Bản sửa mới có backend277/frontend115pass, types/build pass; xem báo cáo Flashcard_Quiz_UI_Fix.

7. **Đối chiếu tỷ lệ Quiz thấp từ lần thử tiếp theo của người dùng.** 16 ứng viên MCQ riêng biệt lưu gần nhất: 3 accepted, 6 needs_review, 7 rejected; 6 unsupported_answer_claim, 1 mcq_answer_revealed_in_question. Consistency thiếu ở13 ứng viên, grounding thiếu ở9 (các số chồng nhau). 16 generate calls gần nhất đều succeeded, model thực trả về gpt-4o-mini-2024-07-18. Không kết luận transport/API hỏng hay tự gán điểm cho semantic verdict uncertain. Bàn giao ví dụ/rubric đánh giá worksheet và exact source grounding để phân biệt nguồn thiếu lời giải với câu sinh sai; không nới gate. Đại đã sửa routing V1 sang review_llm_model, ghi reviewer identity, chọn scope unit có nguồn và tự dừng sau 3 request không tăng ngân hàng. Auto mode bỏ qua scope thiếu dữ kiện theo mã lỗi ổn định. Không cần Huy sửa lại các phần backend/UI này. Chưa đổi model/cấu hình hoặc chạy so sánh paid model ở đợt chẩn đoán này. Báo cáo: `output/reports/MCQ_Acceptance_Diagnosis_2026-12-14.json`; 16 rows là ứng viên riêng biệt, không khẳng định luôn tương ứng1:1với lượtUI do dedupe/cache.

8. **Output bị cắt ở lượt smoke mới.** Model thực gpt-4o-mini-2024-07-18, task content_generate:mcq trả provider_incomplete, input2476/output4096/thinking0 tokens, latency khoảng85.6s. Cận output cấu hình hiện tại4096; chưa lưu incomplete_details nên không suy thêm nguyên nhân ngoài số đo. Đại giữ cap, map thông báo Việt và dừng batch, không tăng budget hoặc gọi retry tự động. Huy cần replay/corpus, phân tích khả năng sinh JSON dài/lặp và đề xuất task-specific output/schema/prompt tương thích để Đại nối transport nếu cần; không sửa provider/schema/threshold production khi chưa đồng thuận. Scoped candidate trước đó vẫn thiếu grounding/consistency dù review trả response thành công: phân biệt supported/unsupported/uncertain và nguồn bài tập chưa có lời giải; không coi model verdict uncertain là lỗi mạng hoặc tự chấm1.0. Xem report MCQ_Efficiency_Fix và metadata đã lọc; không chia sẻ key hoặc raw response riêng tư.

**Đầu ra cần bàn giao:** commit runtime/test tách proposal, bảng đã làm/chưa đo/phụ thuộc bằng tiếng Việt, fixture/replay tự biên soạn hoặc được phép, expected outcomes và kết quả lệnh test thật, schema/version migration nếu cần, hướng dẫn paid smoke có giới hạn. Giữ confidential key/credential/raw response. Chưa có đồng thuận thay contract/provider/algorithm/threshold thì nộp đề xuất trước; không tự rollout model, download weights hoặc gọi paid API thêm. Không dùng XFAIL để tuyên bố P0 hoàn tất.

---

## Lịch sử tiếp nhận H07 (11–12/12/2026)


[Mục lục](README.md) · Cập nhật tiếp nhận ngày **12/12/2026**.

Kết quả Huy bàn giao ngày 11/12/2026 tại commit `410761a`: [báo cáo AI và fixture](../docs/ai/HANDOVER_07_REVIEW.md), [đề xuất contract](../docs/ai/HANDOVER_07_CONTRACT_PROPOSAL.md), [kế hoạch benchmark](../docs/ai/HANDOVER_07_BENCHMARK_PLAN.md).

## Trạng thái tiếp nhận

| Phần việc | Kết quả / giới hạn |
| --- | --- |
| Runtime Core hiện hành + pack 07 | 411 Python tests pass, gồm 3 case real API/model đã opt-in; provider/default model được vá theo yêu cầu mới, thuật toán/gate/BKT giữ nguyên |
| Lỗi Mindmap Huy chỉ ra | Đã sửa dedupe theo node ID, giữ concept cùng nhãn khác nghĩa; BKT/cạnh/link luyện riêng; frontend test + browser 390px/1440px pass |
| PDF/source/quality adapters | 5 PDF Huy qua regression và live Next/API/PostgreSQL riêng; exact spans được đối chiếu, confidence thiếu giữ null, scan needs_ocr |
| Compact/evidence/BKT | Adapter tests Core pass; giữ gate và primary-concept policy; không biến SM-2 thành BKT |
| Human evaluation | Có adapter `HumanEvaluationRecord`, fingerprint/revision/owner guard và CLI `--content-review-bindings`; thiếu human labels giữ draft/uncertain |
| Sidecar mới trong proposal | **Chưa đưa runtime**: page-measurement, quiz-guidance, concept-bindings đều draft/design examples; Core hiện extra=forbid |
| OCR/hints/distractor/sense/benchmark | Chưa có engine/evaluator/sense registry/human gold đủ điều kiện; không thể gọi đây là tích hợp model production hoàn tất |

Probe JavaScript của Huy đã chuyển ca KNOWN GAP thành acceptance đúng: hai node khác ID cùng nhãn đều hiện, omitted=0. Cả 3 probe pass; frontend cũng giữ acceptance bằng fixture Huy. Chi tiết và lệnh ở [06 · Kiểm thử](06_KIEM_THU_VA_XU_LY_SU_CO.md).

## Prompt gửi Huy cho vòng tiếp theo

Sao chép phần dưới dấu phân cách. Phần web/DB/API/auth/deployment vẫn do Đại phụ trách.

---

Bạn là **Phan Nhật Huy — Data & AI / Research Lead của EduMind AI**. Đại đã tiếp nhận commit `410761a`, chạy 411 test Core (gồm OpenAI/BGE thật đã được người dùng cho phép), 5 PDF qua API/worker/DB thật và sửa lỗi Mindmap lọc mất concept cùng nhãn khác ID. Đọc `docs/ai/INTEGRATION_CONTRACT.md`, `HANDOVER_07_REVIEW.md`, `HANDOVER_07_CONTRACT_PROPOSAL.md`, `HANDOVER_07_BENCHMARK_PLAN.md` và `readme_dai/{03,04,06}*` trước khi làm.

Không cần làm lại bộ fixture đã bàn giao. Hãy xử lý chính xác các phần còn mở sau:

1. **Kiểm chứng model/routing và chất lượng với cấu hình mới.** Theo yêu cầu mới, Đại đã vá provider chỉ gửi reasoning cho họ model hỗ trợ, mặc định main/fast/review là gpt-4o-mini, fallback embedding revision none/fixture khi không dùng BGE; không đổi thuật toán/gate/BKT. Core411/backend252/frontend108 pass; đã thử paid inference có giới hạn, xem phần bổ sung bên dưới. Cung cấp ma trận Structured Outputs, chi phí/latency/accepted rate trên corpus được phép và model tài khoản truy cập được. GPT-4o mini/4.1 mini có lịch ngừng 14/01/2027 theo OpenAI; đề xuất cấu hình kế nhiệm và test, không tự rollout hoặc gọi paid API. Probe dedupe Mindmap đã 3/3 pass, không cần sửa lại.
2. **Chốt đề xuất contract trước khi thêm runtime.** Ba sidecar hiện vẫn draft. Nộp version/type/nullability, producer–consumer, identity/fingerprint/revision, acceptance cases và phương án opt-in tương thích; phân biệt phần đã có code với design example. Không nhét field optional vào contract extra=forbid hoặc tự bật draft ở production.
3. **Đánh giá OCR/page/formula và guidance.** Chuẩn bị phương án engine/evaluator, nguồn gold/quyền sử dụng và tiêu chí kiểm chứng. Phân biệt engine confidence, character integrity, CER và formula accuracy. Hint/distractor cần evidence và semantic leakage/grounding review; private answer/rationale chỉ được xuất sau chấm. Chưa được đo thì trả null/not_evaluated/needs_review, không bịa số hoặc suy rationale từ chuỗi ở UI.
4. **Registry concept và provenance.** Handover đã xác nhận normalizer chưa có sense disambiguation. Đề xuất registry version, alias ambiguous/resolved và cách giữ IDs hiện hành qua preparation/re-extraction; không tự gộp BKT lịch sử theo nhãn. Giữ primary-concept policy; mapping unknown sau normalize/cross-page không được nâng exact nếu chưa đối chiếu raw.
5. **Human labels cho export đánh giá.** Backend đã có `content_reviews → HumanEvaluationRecord`, CLI `--content-review-bindings` và `content_human_evaluations.json`. Cung cấp gold IDs/crosswalk, rubric version, correctness/grounding, annotator reference và timestamp có timezone. Verified correction note không mặc nhiên chứng minh AI đúng. V1 artifact review không được gán sang QAReviewBundle V2 khác prediction; phải khớp fingerprint/revision. Chưa có human annotation thì giữ draft/uncertain.

**Ràng buộc:** Không tự đổi algorithm/provider/schema/threshold Quality Gate/DQS/BKT hoặc cấu hình phục vụ hiện tại. Những thay đổi AI mới ở trên cần đề xuất/đồng thuận trước khi implementation/rollout; chưa có cho phép thì không gọi paid inference/download model. Không sửa web, DB, API/auth/deployment của Đại. Chạy offline fixtures được phép trước.

**Đầu ra:** Bảng đã làm/chưa đo/phụ thuộc; path/fixture và expected result; lệnh test + kết quả thật; đề xuất release có version; danh sách chính xác dữ liệu/schema Huy bàn giao để Đại nối tiếp. Không báo hoàn thành OCR/human benchmark hoặc production AI khi chỉ có fixture/design examples.

## Bổ sung từ thử nghiệm OpenAI thật ngày 12/12/2026

Đã có xác thực OpenAI/Structured Outputs thật, preparation, Flashcard/Quiz accepted, chấm server và BKT idempotent; cache được kiểm tra bằng job thật. Không sửa thuật toán trong Core ở vòng này. PDF tự biên soạn có lớp chữ/Unicode/evidence: `output/pdf/EduMind_AI_Tai_lieu_test_CSDL.pdf`, bản cuối 2 trang, SHA256 `82ac17165b484f7ef8997966560d4f149a4f0af19ec4220dc12917ca78554a5b`.

Gửi Huy phần bổ sung sau cùng prompt chính:

> 1. **Lỗi tóm tắt nhiều chương có thể tái hiện bằng API thật.** Với PDF 2 trang trên, preparation có 3 unit valid/3 evidence, job summary trả `duplicate_claim_id` cả lần đầu và một lần retry. `ai_core/edumind_ai_core/v2/generation.py`, `_summary()` gom `draft.claims` của các chương rồi kiểm ID toàn cục (khoảng dòng 209-231), nhưng các lượt LLM độc lập có thể cùng tạo `c1`. Hãy xử lý namespace/cross-reference nhất quán tại producer, không bỏ kiểm uniqueness, không chỉ đổi field ID mà bỏ sót `ChapterSummary.claim_ids`. Thêm test hai chương cùng local claim ID, round-trip/reduce/source mapping và chống chồng ID. Bản 1 trang đã tạo summary accepted, nên không kết luận API OpenAI hỏng.
>
> 2. **Extraction chưa giữ quan hệ dạng structured cho Mindmap.** Tài liệu nêu rõ “Khóa ngoại tham chiếu Khóa chính”, gồm trang riêng mô tả chủ thể/đích/chiều quan hệ. Preparation vẫn chỉ trả 3 unit definition/fact, không có `unit_type=relation`; `_mindmap()` chặn `no_explicit_relations` đúng chính sách. Hãy đánh giá extraction prompt/normalization/contract của relation, đảm bảo subject/object là concept IDs canonical hợp lệ, có evidence thật và không suy diễn quan hệ từ co-occurrence. Thêm replay fixture cho PDF và acceptance từ preparation tới Mindmap, kèm tỷ lệ thành công trên corpus được phép. Không ép backend tự dựng cạnh hoặc đổi fact thành relation.
>
> 3. **Model alias và snapshot trong lineage.** OpenAI nhận `gpt-4o-mini`, trả metadata `gpt-4o-mini-2024-07-18`; `KnowledgeUnit.extraction_model` dùng resolved model trong khi `PreparationIdentity` dùng alias. Strict contract ném `Extraction lineage mismatch`. Đại đã khắc phục cấu hình local/Docker bằng pin snapshot thật, giữ nguyên guard và ghi nhận đúng telemetry. Huy đề xuất cách biểu diễn requested/resolved identity tương thích để alias không gây crash, không ghi giả model trong metadata hay nới lineage. Chưa thay schema khi chưa chốt contract.

Đầu ra cần có test offline tái hiện cả ba vấn đề và hướng dẫn paid smoke có giới hạn; không tự gọi thêm API hoặc thay đổi phục vụ mặc định. Response/debug cục bộ có thể chứa câu trả lời nên không đưa toàn bộ artifact riêng tư lên Git; chỉ chia sẻ fixture tự biên soạn được cho phép và metadata đã lọc.

## Đối chiếu mới trên đúng tài khoản Đại — 12/12/2026

Đã chạy lại bằng tài khoản admin được người dùng chỉ định và PDF đã có: document `6785a3984676486f817630f555f3a074`, 2 trang, SHA256 như trên. Không sửa file trong `ai_core/`. Báo cáo gọn đợt này: `output/reports/EduMind_Web_Review_2026-12-12.json`; chi tiết job private ở `tmp/review-audit/live-functions.json`.

| Ca thật | Kết quả | Yêu cầu Huy |
| --- | --- | --- |
| Preparation `7013fdd3b88e4fb29d7e9fa6999f28c2` | completed, 8.16s | Giữ provenance, kiểm tra relation extraction |
| Flashcard `6577947b501447e8983da04df3977c6f` | accepted1, 10.28s | Không cần nới gate |
| MCQ `cc2ddc3daa7a498588b61751fba6f33a` | accepted1, 8.12s; server chấm100%, submit lặp idempotent | Không có key/explanation trước submit |
| Summary `9f42731db1444e4d810864aa34075689` | accepted1, 12.17s | `duplicate_claim_id` ở lần trước là lỗi phụ thuộc ID LLM, chưa được vá; cần replay offline xác định với hai chương cùng `c1` |
| Mindmap `ed610d0a4d644f99bb89342a6f516bab` | failed `no_explicit_relations`, 2.11s | Vẫn tái hiện dù nguồn có câu quan hệ; không ép backend tự tạo semantic edge |
| V1 Flashcard/MCQ | đều needs_review, DQS null, payload không public | Semantic review completed nhưng thiếu consistency/grounding; warnings components_not_evaluated, answer_content_grounding_rubric, acceptance_thresholds_not_calibrated. Đánh giá coverage/rubric, không điền điểm giả |

**Bổ sung vào prompt gửi Huy:**

- Viết fixture tái hiện summary collision độc lập sự ngẫu nhiên của OpenAI; namespace claim ID và mọi cross-reference đồng bộ trước reduce. Một lần summary thành công không chứng minh đã hết lỗi.
- Với PDF CSDL trên, xác minh extractor sinh relation có subject/object canonical và evidence đầy đủ từ câu “Khóa ngoại tham chiếu Khóa chính”. Bàn giao counts definition/fact/relation, reason không nhận relation, accepted/rejected và test end-to-end. Thiếu relation phải trả trạng thái rõ ràng; không tự tạo quan hệ từ đồng xuất hiện.
- Chốt requested/resolved model identity. Snapshot pin chỉ là workaround cấu hình. Lập kế hoạch chuyển model trước **14/01/2027**, kiểm tra tài khoản truy cập/Structured Outputs/lineage/chi phí trước rollout. Nguồn lịch ngừng: [OpenAI Deprecations](https://developers.openai.com/api/docs/deprecations).
- OCR/ToUnicode/CER/formula evaluator, sense disambiguation, Socratic/distractor rubric và human gold 10–30 PDF vẫn chưa có nghiệm thu nghiên cứu. Tách rõ confidence từ engine với tính nguyên vẹn ký tự; thiếu phép đo trả null. Guidance có evidence, chống lộ đáp án trước submit, giải thích riêng từng distractor sau chấm. Không coi 3 câu dẫn tĩnh của client là AI guidance đã đánh giá.
- V1 cần làm rõ thành phần consistency/grounding chưa được chấm dù semantic review completed, yêu cầu thêm gì từ adapter backend và corpus/rubric nào để đánh giá. Chưa đo giữ needs_review, không đổi ngưỡng hay gán DQS.
- Bàn giao code/test/fixture có version và bảng đã làm/chưa đo/phụ thuộc; human annotation phải có annotator/rubric/revision đúng prediction. Tập PDF 2 trang chỉ đủ smoke, không thay benchmark hoặc hiệu chỉnh BKT.

**Đại đã xử lý:** tổng quan bố cục mở ngay và phân biệt knowledge-map accepted; topic từ nguồn; Dagre layout; Admin review UI; account/password; compact report; DB/env/pricing; responsive/semantic colors/GPU. Các đề xuất PDF.js, SSE, cloud notes/SM-2 vẫn là backlog Product của Đại (xem 04), không chuyển toàn bộ trách nhiệm cho Huy. Huy chỉ cần phối hợp contract phần AI liên quan. Không gửi key, mật khẩu hay raw response riêng tư kèm prompt.
