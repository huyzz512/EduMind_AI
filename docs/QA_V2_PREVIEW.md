# QA v2 preview

The document's **AI v2** tab supports **Hỏi đáp có nguồn**. Prepare validated
knowledge first, enter a question (2–1000 characters), opt in to external AI
processing, then submit. The worker adds missing local BGE vectors, combines
PostgreSQL FTS and pgvector top-20 retrieval with RRF, reranks locally, and selects
up to four passages within a provider-budgeted 4000-token source budget. The complete
QA prompt has a separate model profile budget check. Query, generation, judge,
and critic calls run only for an explicit consented job.

SQL applies owner, document hash, embedding identity and prepared chunk scope
before limiting results. QA generation refuses foreign/stale context and unknown
citations. Answers must pass Quality Gate v2; source page links open the reader.
Insufficient evidence produces a fixed abstention, accepted-answer count zero,
and no fabricated quality score. Unknown/unaccepted model content stays private.
Queue leases, cancellation, idempotency and existing per-owner limits apply.
Changing the question changes the browser retry key without storing its text in
sessionStorage. Physical OpenAI calls retain the existing usage instrumentation.

## Local model setup

Run `python tools/download_qa_reranker.py` explicitly in an environment containing
`huggingface_hub`. Default public model:
[cross-encoder/mmarco-mMiniLMv2-L12-H384-v1](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1).
The downloader resolves a commit and fetches an allowlist of safetensors and
tokenizer assets. It prints the two settings to put in the private environment:

```dotenv
AI_V2_QA_ENABLED=true
QA_RERANKER_MODEL_PATH=/models/qa-reranker/snapshots/1427fd652930e4ba29e8149678df786c240d8825
QA_RERANKER_REVISION=1427fd652930e4ba29e8149678df786c240d8825
QA_RERANKER_DEVICE=cpu
QA_CPU_THREADS=2
QA_RERANKER_BATCH_SIZE=4
QA_RERANKER_MAX_LENGTH=512
AI_V2_QA_TOP_K=4
AI_V2_QA_TOKEN_BUDGET=4000
AI_V2_QA_MIN_RELEVANCE=0.5
```

Queue, generation, real BGE and OpenAI must also be configured. Recreate backend
and v2-worker after changing settings. Weights are mounted read-only, outside
images. The worker checks hashes and loads both models once, then advertises a
separate `v2_qa` heartbeat. API submissions require that heartbeat. Status checks
only inspect the manifest; they never load weights or call an AI service. A model
warm-up failure leaves other worker jobs available and QA unavailable. Restart
the worker after fixing its model configuration. Templates keep QA disabled.

The revision records SHA-256 asset fingerprints and the reranker max length.
Pair truncation to 512 tokens affects ranking; original source text stays intact
for generation/citation validation. The starting relevance score cutoff **is not
a calibrated probability**. Tune it using development labels and freeze it before
evaluating the held-out test set. Do not infer Vietnamese answer accuracy from
the model name or from an English synthetic smoke check.

## Verification and rollout

`tools/check_qa_local.py` is an explicitly enabled real local-model/pgvector/FTS
engineering smoke check. It uses synthetic data and a labelled test token counter;
it makes no OpenAI calls. It creates unique tables in a disposable PostgreSQL
schema inside a transaction and rolls back the entire schema on exit. Set
`QA_SMOKE_ALLOW_TEMP_SCHEMA=true` only when deliberately running this check.

Worker run metadata records retrieval versions, scores, source IDs, cutoff,
token budget, added vector count and elapsed time; it does not copy question or
source text into retrieval telemetry. Questions remain private job input, and
accepted/rejected saved artifacts remain available to the authorized evaluation
export workflow described in [AI_MEASUREMENT_AND_REVIEW.md](AI_MEASUREMENT_AND_REVIEW.md).

Gold answer accuracy, Vietnamese retrieval recall and abstention calibration
remain **unmeasured** until human reviewers provide labels. `AI_PIPELINE_V2_ENABLED`
remains off and v1 remains the serving default. This is a manually selected local
preview, not release approval. No schema migration is required beyond `0011`.

New runs save all pre-cutoff candidate scores and the hashes of current source
chunks, alongside the existing selected-passage metadata. These private snapshots
support the [offline human review and cutoff calibration](QA_HUMAN_REVIEW.md)
workflow. Older selected-only traces remain ineligible for calibration.
