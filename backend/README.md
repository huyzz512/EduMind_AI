# EduMind AI Backend

FastAPI + PostgreSQL/pgvector, authenticated document APIs and asynchronous AI workers.

Current worker setup, migration and regression-test instructions: [Worker reliability](../docs/WORKER_RELIABILITY.md).

AI usage, admin reports and private benchmark exports: [Measurement and review](../docs/AI_MEASUREMENT_AND_REVIEW.md).

Local hybrid retrieval and source-cited QA: [QA v2 preview](../docs/QA_V2_PREVIEW.md).

Private offline QA review form, gold import and development-only cutoff calibration:
[Human QA review](../docs/QA_HUMAN_REVIEW.md).

Run `python -m app.workers.pdf` independently of the API for durable upload processing. The opt-in v2 worker runs with `python -m app.workers.v2`; v2 remains a preview and does not automatically replace v1 serving.
