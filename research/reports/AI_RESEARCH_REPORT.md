# EduMind AI — Research Report

Ngày: 16/10/2026, Asia/Saigon. Status: **NOT YET EVALUATED** trên corpus mục tiêu.
Đây là báo cáo phương pháp và kết quả kiểm định engineering hiện có; chưa phải
kết quả thực nghiệm nghiên cứu với Gemini/BGE và human gold.

## 1. Research Objectives

RQ1: PDF cleaning/chunking/extraction giữ nguồn và nội dung như thế nào?
RQ2: Knowledge/evidence và retrieval có cải thiện correctness/grounding không?
RQ3: Quality Gate ảnh hưởng quality/yield và loại lỗi nào?
RQ4: Đánh đổi quality, acceptance, latency, model usage và chi phí ra sao?
RQ5: BKT và 60/30/10 recommendation hành xử thế nào trong sequence kiểm thử?
RQ5 hiện chỉ kiểm định thuật toán, không trả lời causal learning improvement.

## 2. Dataset Description

Chưa có pilot corpus được phê duyệt hay human gold trong repository. Dataset
manifest ví dụ cũ rỗng. PDF fixture/test và demo do developer tự soạn; gồm tiếng
Việt/English, nhiều trang, scan/blank, heading/header/footer, layout và file lỗi.
Demo hiện có ba phát biểu về TCP/UDP/IP, một trang và một query. Quy mô này chỉ
kiểm thử plumbing, không đại diện giáo trình, ngành học hoặc ngôn ngữ đa dạng.

Dataset Management hỗ trợ JSON/JSONL, recorded permission, checksum/file bounds,
duplicates, page/status/topic statistics và split theo hash/reviewed groups. Gold
schema hỗ trợ flashcard, MCQ, Q-A-Evidence, concept labels và reviewer records.
Gold source quotes được audit theo document hash, dataset version và raw page.

## 3. Experimental Setup

Engineering environment đã đọc trực tiếp: Windows AMD64, CPython 3.13.12, PyMuPDF
1.28.2, NumPy 2.5.4, Pydantic 2.14.1, pytest 9.1.1. Lightweight dependencies hợp lệ
qua pip check. Chưa cài/kiểm định FlagEmbedding/torch runtime hoặc BGE weights.
Bounded real E2E smoke đã chạy extraction, fixture retrieval, summary và Quality Gate
với `gemini-3.5-flash-lite`. Extraction valid 3/3 units/evidence; summary có 3 exact
grounded claims, 1 uncertain composed claim và được giữ `needs_review`. Kết quả này chỉ
xác minh integration/policy trên nguồn synthetic, không chứng minh chất lượng nghiên cứu.

Default mode fixture_test: deterministic extractive provider và hashed lexical
vectors. BKT mode simulated_test. Real modes cần credentials, ngân sách được cấp,
local pinned BGE revision và resources. Human evaluation cần reviewed gold riêng.
Runner ghi config, manifest/source hashes, source chunks, prompt version trong raw
request, model metadata, usage khi có, seed, timestamps, latency, predictions/errors.

## 4. Baseline Methods

Baseline A: PDF raw text → provider trả answer và exact citations. Không cleaning,
extraction hoặc retrieval. Raw text vượt context ceiling thì báo failure.

Baseline B: PDF raw block → fixed word chunks → embedding/retrieval → provider.
Không structure-aware cleaning/extraction/gate. Chunk IDs/version tách khỏi EduMind.

Ba method dùng chung source/question/provider/output cap và context word ceiling.
EduMind có thêm extraction call; call/attempt/token usage phải đọc cùng quality và
yield. Cùng model không đồng nghĩa cùng tổng chi phí. Không gửi gold answer vào
prompt. Benchmark hiện so sánh practice-answer output; chưa suy rộng kết quả sang
tất cả loại học liệu. Các generator khác có offline pipeline/tests riêng.

## 5. Proposed Method

PDF → parsing → conservative cleaning → structure-aware chunking → knowledge
extraction → concept normalization/evidence linking → embedding/retrieval → typed
practice generation → hard schema/source validation → Quality Gate và DQS.

Raw/clean riêng; mapping unknown không giả exact offset. Model output là candidate.
Support/equivalence chưa xác minh giữ uncertain/needs_review. DQS:
0.25G + 0.20Completeness + 0.20Consistency + 0.15Coverage + 0.10Uniqueness + 0.10Format.
Thiếu component giữ null; không đổi trọng số để che thiếu metric. Coverage nội bộ
của gate là extracted-concept scope, không đồng nghĩa gold Concept Coverage.

## 6. Evaluation Protocol

Chọn nguồn hợp pháp và ghi permission evidence. Review near-duplicate/chapter
groups; tách development/test trước tuning. Tune prompts/thresholds trên development,
freeze source hashes/splits/model/runtime/versions rồi chạy independent test.
Annotator ghi pseudonymous identity, rubric version và timestamp. Output LLM chưa
review không được coi gold. Multiple reviewers cần adjudication trước metric.

Rubric: correctness = nội dung/đáp án thực sự đúng theo nguồn và câu hỏi;
grounding = tất cả factual claims được evidence hỗ trợ; uncertain nếu chưa đủ
đánh giá. MCQ cần một đáp án, options distinct và explanation nhất quán. Concept
labels xác nhận nội dung thay vì chỉ chép ID từ model. Người review xác minh quote
ở trang nguồn; quote có thật vẫn có thể không chứng minh claim.

Raw predictions được giữ cả failure/reject/review. Qrels phải đúng chunk version
của mỗi method và khai complete rõ ràng. Các output không overwrite nghiên cứu
cũ. API hàng loạt cần ngân sách riêng; logical call limit và provider retry bounds
được ghi minh bạch. Giá API chưa được xác minh thì cost chưa được đo.
Sau inference, human annotations gắn vào actual prediction fingerprint và frozen
rubric; saved-run evaluation tính lại metrics mà không sinh output mới hoặc trả
thêm tiền API. Stale labels bị từ chối; annotation coverage/uncertain có mẫu số riêng.

## 7. Metrics

| Metric | Định nghĩa / mẫu số |
| --- | --- |
| Source Coverage | Reference chunk IDs có citation đúng nguồn / reference chunks |
| Duplicate Rate | Excess exact/normalized duplicate answers hoặc confirmed duplicate artifacts / all attempts/candidates; scope ghi trong method |
| Correctness | Adjudicated correct labels / decided reviewed labels; uncertain và chưa review không có nhãn quyết định |
| Groundedness | Supported factual claims / assessed claims khi scope đầy đủ; uncertain giữ unevaluated |
| Invalid Schema Rate | Schema failures / all attempts/candidates |
| Concept Coverage | Reviewed covered gold concept IDs / gold reference concept IDs |
| Recall@k | Relevant retrieved hits / labelled relevant chunks |
| Precision@k | Relevant hits / k, kể cả khi trả ít hơn k |
| MRR | Mean reciprocal rank của first relevant hit trong k; no hit = 0 với nonempty qrels |
| Processing Latency | Tổng measured wall-clock milliseconds / số samples |
| Accepted Artifact Rate | Gate accepted / all attempts/candidates |
| Rejection Rate | Gate rejected / all attempts/candidates; failures/review giữ riêng |
| Weak-topic Selection Rate | Selected primary weak-concept questions / total selected |

Zero denominator hoặc thiếu labels/context → not_evaluated. Empty relevant set có
undefined recall/RR. Macro summaries báo evaluated sample denominator; phải đọc cả
failure counts, không diễn giải partial mean như full-corpus score. Correctness và
grounding khác nhau. Source Coverage không phải raw character recovery recall.

## 8. Results

**Kết quả nghiên cứu: NOT YET EVALUATED.** Chưa có corpus mục tiêu, human gold,
real Gemini benchmark/BGE inference, measured API cost hoặc learner study.

| Chỉ tiêu đề xuất | Mục tiêu | Kết quả nghiên cứu |
| --- | --- | --- |
| Source Coverage | ≥90% | NOT YET EVALUATED |
| Duplicate Rate | ≤5% | NOT YET EVALUATED |
| Correctness | ≥85% | NOT YET EVALUATED |
| Groundedness | ≥90% | NOT YET EVALUATED |
| Invalid Schema Rate | ≤2% | NOT YET EVALUATED |
| Concept Coverage | ≥80% | NOT YET EVALUATED |
| Weak-topic Selection Rate | mục tiêu 60% | NOT YET EVALUATED trên pool thực |

Engineering evidence: 294 tests passed, 2 real smoke tests skipped. Terminal demo
exported năm candidates (summary/flashcard/MCQ/mindmap/practice), không generation
failure; cả năm qua exact-extractive fixture rubric. A/B/EduMind chạy được trên
PDF synthetic và xuất JSON/CSV/Markdown/raw traces. Labelled fixture tests kiểm
chứng Recall@k/MRR/correctness/coverage theo kỳ vọng do developer định nghĩa.
Các số này không dùng để tuyên bố đạt bảng mục tiêu phía trên.

## 9. Error Analysis

Negative tests xác nhận: evidence missing/fabricated/wrong-document/wrong-quote
bị chặn; wrong MCQ answer mâu thuẫn với explanation/source bị reject; confirmed
contradiction bị reject; paraphrase chưa có evaluator giữ needs_review. Similarity
cao tạo semantic duplicate candidate, không tự xác nhận; pair classifier có thể
xác nhận hoặc bác. Source mapping sau Unicode/whitespace đổi giữ unknown.

Khi nối demo đã phát hiện và sửa lệch concept/evidence/knowledge IDs trong fixture
MCQ/mindmap. Dataset JSONL/status validation thực ra đã có từ lượt trước; audit
đã sửa nhận định thiếu phần này, không tạo implementation trùng. Benchmark không
âm thầm bỏ provider failures hoặc coi thiếu nhãn là perfect score.

## 10. Limitations

OCR engine chưa có. Reading order nhiều cột/bảng/diagram chưa đảm bảo. Heading và
header/footer heuristics có warnings; không tự xóa nội dung lặp. NFC mapping chưa
có character-by-character alignment. Whitespace budgets không phải model token
budgets; BGE kiểm tokenizer thật khi runtime sẵn sàng, Gemini có request byte guard.
Semantic grounding/duplicate cần independent evaluator hoặc human review. Default
gate/BKT/mastery thresholds chưa calibrated/fitted. Local exact search chưa phải
production pgvector. Chưa có tài khoản/model/corpus thực cho performance claims.

## 11. Threats to Validity

Synthetic sources và extractive fixture quá dễ, lexical vectors không đại diện
semantic retrieval. Single query và tiny sample không cho statistical inference.
Chưa có inter-annotator agreement hoặc independent gold. Extra extraction làm
methods khác call budget; cần so sánh quality–yield–cost thay vì quality đơn lẻ.
Version/API drift và hardware có thể đổi kết quả real. Incomplete qrels hoặc
near-duplicate leakage chưa review có thể bias metric. Automated judge không
được coi ground truth. BKT simulation không chứng minh causal learning benefit.

## 12. Future Improvements

Cấp corpus PDF hợp pháp và independent annotations; validate/freeze split; chuẩn
bị approved local BGE runtime, chạy smoke/measure memory/latency; cấp ngân sách
Gemini; calibrate support/duplicate/gate/BKT trên development. Chạy baselines cùng
conditions, phân tích failure/rejection/yield/cost và confidence intervals khi sample
size/phương pháp phù hợp. Sau đó phối hợp Đại tích hợp pgvector/API/transactions và
staging tests, rồi mới thiết kế đánh giá người học thực.

Hướng dẫn tái lập engineering: [CLI](../../docs/ai/CLI_GUIDE.md),
[protocol](../../docs/ai/EVALUATION_PROTOCOL.md),
[benchmark](../../docs/ai/BENCHMARK_GUIDE.md).
