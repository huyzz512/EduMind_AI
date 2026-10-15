# Retrieval and quality implementation

## Embeddings and local retrieval

`ai_core/edumind_ai_core/embeddings/service.py` implements dense BGE-M3 inference
through optional `FlagEmbedding.BGEM3FlagModel`. The upstream model produces
1024-dimensional dense vectors and supports sequences up to 8192 model tokens
([official model card](https://huggingface.co/BAAI/bge-m3)). Constructor and encode
parameters follow the
[official FlagEmbedding implementation](https://github.com/FlagOpen/FlagEmbedding/blob/master/FlagEmbedding/inference/embedder/encoder_only/m3.py).

The adapter requires an existing local model directory plus a pinned 40-character
Hub commit. Its directory name or `config.json` `_commit_hash` must match that
revision. It validates hidden size, fingerprints all local assets, disables remote
code, and loads with Hugging Face offline flags. No model is downloaded. CPU uses
float32; CUDA may use float16. It checks nonempty text, configurable character
limits, actual tokenizer length, vector dimension, finite values and normalization.
Oversize inputs are rejected for rechunking rather than silently truncated.

`FixtureEmbeddingService` is explicitly **fixture_test**: stable SHA-256 token
hashing with counts and L2 normalization. It tests pipeline plumbing and lexical
ranking. It is neither BGE-M3 nor a semantic embedding benchmark.

`LocalVectorStore` performs exact NumPy cosine/dot search. Every operation validates
model ID, revision, dimension, normalization, metric, mode and model fingerprint.
Normalized indexes reject vectors with nonunit norms. Zero/NaN/Inf vectors are
rejected; ties sort by chunk ID. Duplicate chunk IDs must be explicitly deleted
before replacement. Queries intersect document and concept filters; an empty
filter yields zero hits. JSON snapshots carry typed source chunks and numeric
vectors. Loading validates all fields and metadata; no pickle or executable array
payload is deserialized. `save_index` uses exclusive creation unless the caller
explicitly requests overwrite. This adapter supports independent development;
Đại supplies the production pgvector adapter implementing `VectorStoreProtocol`.

`RetrievalService` embeds queries and returns ranked `RetrievalResult` with source
chunks, scores, lineage and measured wall-clock latency. `SourceAwareRAGService`
requires the caller's authorized document IDs, intersects any requested scope,
and rechecks every hit inside `ContextBuilder`. Authorization itself stays in
Đại's backend. Similarity scores do not represent calibrated relevance
probabilities. `min_similarity` is caller-configured; no experimentally calibrated
threshold is claimed.

Context passages are selected in retrieval order, deduplicated by normalized text
within a document and included whole if they fit the `whitespace-v1` text budget.
Oversize passages are skipped with warnings. This budget counts passage text only:
providers must separately reserve instructions/output and measure actual model
tokens. Empty/unauthorized/budget-exhausted contexts return `insufficient_context`.
References supplied by callers are validated against actual source quotes, offsets,
document IDs, page ranges and source spans. If a passage has no supplied reference,
the selector creates a deterministic reference to its real whole-chunk quote.
That reference has `uncertain_claim` and `not_evaluated`; retrieval does not assert
that an answer is grounded merely because a source exists.

Public imports:

```python
from edumind_ai_core.embeddings import BGEEmbeddingService, FixtureEmbeddingService
from edumind_ai_core.retrieval import LocalVectorStore, RetrievalService, SourceAwareRAGService

encoder = FixtureEmbeddingService()  # fixture plumbing only
store = LocalVectorStore(encoder.get_model_metadata())
retrieval = RetrievalService(encoder, store)
retrieval.index_chunks(source_chunks)
context = SourceAwareRAGService(retrieval).retrieve(
    "query", allowed_document_ids=["authorized-document"], token_budget=1024,
)
```

Optional real CPU smoke test (after separately approving/installing model assets
and the embedding extra, with the existing local snapshot available):

```powershell
$env:EDUMIND_RUN_REAL_BGE = '1'
$env:EDUMIND_BGE_LOCAL_PATH = 'D:/models/bge-m3/snapshots/<pinned-commit>'
$env:EDUMIND_BGE_REVISION = '<40-character-lowercase-commit>'
.venv/Scripts/python.exe -m pytest ai_core/tests/test_embeddings.py -m real_model -q
```

The command syntax is exercised by the opt-in test, but real BGE-M3 inference is
**NOT YET EVALUATED** without local weights. Unit tests inject a small fake loader
to verify offline configuration, CPU precision, actual tokenizer bounds and
dimension rejection; they are not model performance measurements.

## Quality gate

`StructuredContentGenerator` creates typed summary, flashcard, MCQ, mindmap and
practice-question candidates from validated knowledge units and an authorized
`RAGContext`. Provider output is parsed without JSON repair, then checked against
the supplied concept, knowledge-unit and evidence IDs. A candidate is never marked
accepted by the generator; that decision belongs to the independent Quality Gate.

`QualityGateService` applies schema and source-reference hard gates before scoring.
It evaluates answer-content grounding, required-field completeness, consistency,
set-level concept coverage, duplicate status and format validity. DQS uses the
documented weights `0.25/0.20/0.20/0.15/0.10/0.10` only when all six components
are available; missing measurements remain `not_evaluated` and yield no DQS.
Invalid schema/evidence is rejected, while uncertain semantic assessments require
review. Every input candidate remains in `DataQualityReport`, including rejected
items, with denominators, rejection reasons and evaluated-claim counts preserved.

Exact and normalized duplicate matches are deterministic. Semantic similarity is
only a review candidate unless an injected pair classifier confirms equivalence.
Likewise, an evidence reference proves that a quote exists at source offsets but
does not by itself prove that every generated claim is supported.

The current thresholds are labelled `uncalibrated-engineering-v1`. They are useful
for deterministic engineering checks, not research acceptance claims. Calibration
still requires a development set, human-labelled evidence and a frozen independent
test set.

## Verification

The complete offline suite covers generated PDF fixtures, dataset validation,
providers, knowledge extraction, embeddings, retrieval, generation and Quality
Gate behavior. Run it with:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest ai_core\tests -q
```

The real BGE-M3 smoke test remains opt-in and is skipped unless pinned local model
assets are explicitly supplied. Gemini transport tests use injected responses; no
paid API call is made by the default suite.
