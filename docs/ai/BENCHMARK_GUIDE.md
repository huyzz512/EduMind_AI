# Benchmark A/B/EduMind

## Human review sau inference

Chạy benchmark với frozen gold/question IDs trước; người review đọc
`raw_predictions.json` rồi tạo `HumanEvaluationRecord` JSON/JSONL. Mỗi record dùng
artifact_id, gold_record_id, prediction_sha256 từ đúng prediction, rubric_version,
correctness/grounding, concept_ids và review status. Human-reviewed records cần
annotator_ref và reviewed_at; draft/uncertain không được giả thành nhãn quyết định.

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core benchmark-evaluate data/exports/run-001 --human-evaluations data/exports/annotations.json --output data/exports/evaluated-001
```

Command template này được exercise với saved fixture predictions trong tests.
`evaluation.review.evaluate_saved_run` tính lại correctness, human grounding,
gold concept coverage và annotation coverage, xuất JSON/CSV/Markdown vào thư mục
mới. Không chạy lại inference hoặc tải model. Fingerprint/rubric/source experiment
identity được kiểm tra, tránh việc sinh câu trả lời mới sau khi người đã chấm câu
cũ. Báo cáo giữ hash của raw predictions gốc để truy lại dữ liệu đã đánh giá.

## Runner

`evaluation/benchmark.py` supplies `BenchmarkConfig`, `BenchmarkQuery` and
`BenchmarkRunner.run(config, manifest, base_directory=..., output_directory=...)`.
Outputs are created exclusively in a new directory. Each prediction is saved
immediately; raw provider requests/responses and failures are retained. Keep these
exports private when source documents are private. Credentials are not in prompts
or serialized provider configuration.

All methods use the same provider/model, question, PDF source hash and context
word ceiling. A sends raw text without retrieval; inputs exceeding the ceiling
fail explicitly. B uses fixed-size raw block word windows plus retrieval. EduMind
uses cleaning, structured chunks, retrieval, knowledge/evidence extraction,
practice-question generation and Quality Gate. EduMind's extra extraction call is
reported rather than hidden as an equal-cost comparison. No gold reference answer
is sent to any method. Baselines output a common answer/citation schema and do not
pretend to have a knowledge graph or production Quality Gate.

The manifest requires permitted local documents and the configured split. Hashes,
paths and PDF validity are checked before each method's provider call. Development/
test exact-hash leakage is rejected. Gold dataset versions, source hashes, query
identity and splits must match. For different chunkers, annotate
`relevant_chunks_by_method`; relevance IDs for a different chunk version remain
unevaluated. Labels declared complete with an empty relevant set are legitimate.

The result stores generation failures, call counts, retry attempt counts, measured
latency, observed input/output token usage when provided, model identity, embedding
revision/fingerprint, prompt versions in raw traces, source chunks and seed. Cost
remains unevaluated without verified unit prices. The call limit counts logical
provider calls; Gemini retries are additionally bounded by its own configuration.
Provider seeds do not guarantee remote-model reproducibility.

Common answer grounding uses exact source-sentence matching; paraphrases require
human/semantic review and remain unevaluated. Macro means state how many samples
were evaluated; always read failure counts beside them. Source Coverage measures
cited reference chunks, not recovered PDF characters. Gold Concept Coverage and
Correctness require separate reviewed artifact labels. Internal EduMind DQS
coverage uses extracted concepts and cannot stand in for gold concept coverage.
Baseline gate acceptance/DQS are undefined because these methods have no gate.

Modes: `fixture_test`, `real_model_experiment`, `human_annotated_evaluation`.
Real modes require explicit `allow_paid_inference`, real embedding metadata and
real provider responses. Human evaluation additionally requires human-reviewed
gold. Fixture results are engineering evidence only. `simulated_test` is used by
the independent BKT/recommendation demo, not to label an LLM experiment.

Use test/development tuning separately; calibrate thresholds on development and
freeze before test. No model download or paid call is triggered by the default
suite. Real research baselines and target metrics are **NOT YET EVALUATED**.
