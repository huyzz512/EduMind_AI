# Evaluation protocol v1

Gold contracts live in `evaluation/gold.py`: flashcard, MCQ, Q-A-Evidence,
concept labels and human artifact evaluations. Record source document/page,
SHA-256, exact evidence quote, split, reference answer and annotation provenance.
Human-reviewed records require pseudonymous annotator and timezone-aware date.
Model predictions are never promoted automatically to gold. Developer fixtures
remain `developer_fixture`. Human correctness requires adjudicated decisions;
uncertain/unreviewed labels are excluded with the evaluated denominator reported.
Benchmark human evaluations must additionally carry the actual answer/citation
`prediction_sha256` from raw predictions and the matching gold rubric version.
Reusing an experiment/query ID with changed generated content cannot reuse its old
human verdict. A stale or missing fingerprint is rejected before metric aggregation.

Freeze document hashes, chapter/near-duplicate groups, annotation rubric, prompts,
provider revisions and thresholds before independent test evaluation. Dataset
split helpers keep exact hashes and reviewed groups together. Gold validation
rejects document/hash overlap across development/test. These checks cannot discover
all semantic near duplicates; a human must review proposed groups before freezing.

Metrics return status/value/numerator/denominator/unit/method. Empty denominators
give `not_evaluated`, never invented zero/perfect scores. Source Coverage is the
fraction of reference chunks cited by valid evidence (not raw PDF character recall).
Concept Coverage is covered reference concepts/reference concepts. Duplicate,
invalid-schema, accepted and rejection rates use all candidates including failures.
Groundedness also reports assessed-claim count so partial evaluation remains visible.
DQS requires all six original weighted components. Correctness is independent
adjudicated human correctness, not schema validity or lexical answer similarity.

Recall@k is relevant hits/labelled relevant chunks; Precision@k uses a fixed k
denominator even with fewer returned hits. Reciprocal rank uses the first relevant
hit within k; MRR is its macro average over evaluated queries. Missing/incomplete
relevance labels are unevaluated. An explicitly empty relevance set has undefined
recall/RR; precision is zero. Latency is measured wall-clock milliseconds, reported
as sum/count. Weak-topic selection uses selected primary weak-concept questions
over all selected questions; it does not establish learning improvement.

Research targets remain **NOT YET EVALUATED**. Fixtures validate engineering,
simulations validate algorithms, real-model runs record actual inference, and human
annotated evaluation additionally requires reviewed labels and frozen protocol.
No commercial calls or model downloads are made by default tests.
