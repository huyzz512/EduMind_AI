# AI Core CLI

Ngoài các stage bên dưới, `benchmark-evaluate RUN --human-evaluations LABELS.json
--output NEW_DIR` áp nhãn vào saved predictions mà không chạy lại model. Xem
[BENCHMARK_GUIDE.md](BENCHMARK_GUIDE.md) cho fingerprints và annotation workflow.

Run from `D:\EduMind_AI` with the workspace interpreter. All new output paths
must be unused; each demo/benchmark creates a new directory. JSON/JSONL output is
UTF-8. Save private input/output under ignored `data/exports/`, never commit it.
Commands return 0 for completed processing, 1 for a partial result/reviewable
processing failure, and 2 for invalid input/configuration/I/O. Quality evaluation
successfully producing rejected artifacts still returns 0: read report statuses.

## One-command offline demonstration

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core demo --output data/exports/demo-001
```

Default mode is `fixture`. A small developer-authored PDF is generated locally.
Parsing, cleaning, chunking, source linking, NumPy index/search, quality scoring,
BKT and selection execute their actual algorithms. Extraction/generation copy
fixture source statements deterministically; vectors use the explicit fixture
encoder. All five artifact types are generated. No remote inference or model
download occurs. Synthetic BKT observations use a pseudonymous simulated learner.
Recommendation uses only accepted MCQ/practice candidates; a small pool reports
fallback and insufficiency rather than faking ten questions.

Exports: `parsed_document.json`, `cleaned_document.json`, `chunks.jsonl`,
`extraction.json`, `knowledge_units.jsonl`, `evidence.jsonl`, `vector_index.json`,
`retrieval_results.json`, `learning_candidates.json`, `quality_results.json`,
`data_quality_report.md`, `observations.json`, `mastery_results.json`,
`recommendation_input.json`, `recommendation_results.json`, `run_summary.json`.
The default synthetic fixture also exports a manifest, benchmark config, and
`benchmark_results.json`; the `benchmark/` directory retains raw traces, per-query
predictions and JSON/CSV/Markdown comparison. No research target is claimed.

Use your own permitted PDF with `--pdf path.pdf --permission-confirmed`. A real
benchmark on that file requires a separate permitted manifest/split and config;
the demo summary records why it was not automatically executed.

## Separate stage commands

After creating the default demo, the following commands use its outputs. Create
the new output directory first:

```powershell
New-Item -ItemType Directory -Path data/exports/stages-001
& '.\.venv\Scripts\python.exe' -m edumind_ai_core dataset-validate data/exports/demo-001/manifest.json --root data/exports/demo-001 --output data/exports/stages-001/dataset.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core dataset-split data/exports/demo-001/manifest.json --seed 42 --output data/exports/stages-001/split.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core pdf-parse data/exports/demo-001/synthetic_source.pdf --document-id synthetic-notes --reference data/exports/demo-001/document_reference.json --output data/exports/stages-001/parsed.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core pdf-clean data/exports/stages-001/parsed.json --output data/exports/stages-001/cleaned.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core pdf-chunk data/exports/stages-001/cleaned.json --output data/exports/stages-001/chunks.jsonl
& '.\.venv\Scripts\python.exe' -m edumind_ai_core knowledge-extract data/exports/stages-001/chunks.jsonl --permission-confirmed --output data/exports/stages-001/extraction.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core embedding-build data/exports/stages-001/chunks.jsonl --extraction data/exports/stages-001/extraction.json --output data/exports/stages-001/index.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core retrieval-search data/exports/stages-001/index.json --query 'What is TCP?' --allowed-document-id synthetic-notes --extraction data/exports/stages-001/extraction.json --output data/exports/stages-001/context.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core content-generate data/exports/stages-001/extraction.json --context data/exports/stages-001/context.json --type summary --output data/exports/stages-001/candidates.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core quality-evaluate data/exports/stages-001/candidates.json --extraction data/exports/stages-001/extraction.json --chunks data/exports/stages-001/chunks.jsonl --reference-concepts data/exports/demo-001/reference_concepts.json --scope demo-set --output data/exports/stages-001/quality.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core bkt-simulate data/exports/demo-001/observations.json --output data/exports/stages-001/mastery.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core recommendation-generate data/exports/demo-001/recommendation_input.json --output data/exports/stages-001/recommendations.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core benchmark-run data/exports/demo-001/benchmark_config.json --manifest data/exports/demo-001/manifest.json --root data/exports/demo-001 --output data/exports/stages-001/benchmark
& '.\.venv\Scripts\python.exe' -m edumind_ai_core report-generate data/exports/stages-001/quality.json --output data/exports/stages-001/quality.md
```

Each parser/subcommand and the complete sequence above is exercised in
`test_cli_workflows.py`. `content-generate --type` also accepts `flashcard`, `mcq`,
`mindmap`, `practice_question`. Fixture MCQ needs at least three distinct source
claims. `dataset-validate` accepts JSONL with `--dataset-version VERSION`.
`gold-validate GOLD.json --parsed PARSED.json --output REPORT.json` verifies
annotation schema, dataset/hash, source pages and exact quotes; repeat `--parsed`
for multiple documents. A verified quote does not prove answer correctness.
`pdf-clean --verified-noise-id ID` removes only caller-verified noise blocks.
`pdf-chunk` exposes `--size`, `--overlap`, `--minimum`, `--maximum`.
Retrieval requires repeated `--allowed-document-id` values from a trusted caller;
it cannot infer user authorization. Optional `--concept-id` intersects the scope.

## Gemini real mode

Supply credentials in the process environment, never JSON files or Git:
`GEMINI_API_KEY` (or `GOOGLE_API_KEY`). The default model is
`gemini-3.5-flash-lite`; optionally override it with `EDUMIND_AI_LLM_MODEL`.
`EDUMIND_AI_LLM_TIMEOUT_SECONDS`, `EDUMIND_AI_LLM_MAX_RETRIES`. Model choice and
account access must be verified before inference. `--mode real` also requires
`--allow-paid-inference` on extraction/generation/demo. CLI configuration does not
approve commercial calls in an agent session; obtain that approval separately.
The opt-in extraction smoke and a bounded synthetic E2E run through fixture retrieval,
real summary generation and Quality Gate passed with `gemini-3.5-flash-lite` on
16/10/2026. The candidate correctly remained `needs_review`; this does not authorize
or substitute for a paid benchmark run.

The opt-in transport/extraction smoke test is:

```powershell
$env:EDUMIND_RUN_REAL_GEMINI = '1'
& '.\.venv\Scripts\python.exe' -m pytest ai_core/tests/test_real_gemini.py -m real_api -q
```

Run only after authorizing its API cost and supplying credentials. It uses small
developer-authored synthetic source statements, disables retries, validates actual
source references and is skipped in the default environment. It does not establish
research quality on a pilot corpus.

## BGE-M3 local real mode

An optional installation extra exists: `pip install -e '.\ai_core[embedding]'`.
This can install large inference dependencies and has not been installed/verified
in the current lightweight workspace. Supply separately approved existing model
assets and set `EDUMIND_BGE_LOCAL_PATH` and `EDUMIND_BGE_REVISION` (pinned 40-hex
commit). The adapter fingerprints assets and uses offline loading; it never
downloads weights. `embedding-build` and `retrieval-search` accept `--mode real`
and `--device cpu` or a supported CUDA device string. Fixture and real index
metadata are incompatible by design. Actual BGE inference remains unverified.

For a real full demo, both Gemini access and approved local BGE assets are needed:

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core demo --pdf approved-source.pdf --permission-confirmed --mode real --allow-paid-inference --output data/exports/real-demo-001
```

This is an opt-in command template, not an executed experiment. Human-reviewed
gold/correctness is still required for research conclusions. See
[BENCHMARK_GUIDE.md](BENCHMARK_GUIDE.md) and [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md).
