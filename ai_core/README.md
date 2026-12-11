# EduMind AI Core

Package Data & AI độc lập của Phan Nhật Huy. Có dataset JSON/JSONL, parser PDF thật,
cleaning/chunking có nguồn, extraction/evidence, OpenAI và BGE adapters, local vector
retrieval/RAG, năm loại học liệu, Quality Gate/DQS, BKT/recommendation, gold metrics,
benchmark A/B/EduMind và CLI end-to-end.

Sau khi chuyển provider: **349 passed, 3 skipped** trong default suite. OpenAI
transport được kiểm thử bằng HTTP inject; smoke thật là opt-in và không chạy mặc
định để tránh phát sinh chi phí. BGE-M3 local vẫn là smoke opt-in. Các kết quả
model trong default suite là fixture/injected
responses; PDF, thuật toán và local vector math chạy thật. Chưa có benchmark nghiên
cứu trên corpus mục tiêu, human gold hoặc người học thật.

## Cài đặt và kiểm thử

Từ `D:\EduMind_AI`, dùng Python >=3.11. Workspace hiện đã có venv, không cần tạo lại.
Trên máy này, interpreter thực để tạo venv mới khi cần:

```powershell
& 'C:\Users\nhath\AppData\Local\Programs\Python\Python313\python.exe' -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -e '.\ai_core[test]'
& '.\.venv\Scripts\python.exe' -m pytest ai_core/tests -q
& '.\.venv\Scripts\python.exe' -m pip check
```

Snapshot `requirements-dev.lock` ghi environment lightweight Windows đã resolve,
không khóa runtime BGE và không là lock đã xác minh mọi nền tảng:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r ai_core/requirements-dev.lock
& '.\.venv\Scripts\python.exe' -m pip install --no-build-isolation --no-deps -e ai_core
```

Máy hiện được kiểm tra: CPython 3.13.12 AMD64, PyMuPDF 1.28.2, NumPy 2.5.4,
Pydantic 2.14.1, pytest 9.1.1. `pip check` không có broken requirements.

## Demo và export

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core demo --output data/exports/demo-001
& '.\.venv\Scripts\python.exe' -m edumind_ai_core --help
& '.\.venv\Scripts\python.exe' -m edumind_ai_core validate-manifest ai_core/examples/empty_manifest.json
```

Demo mặc định tạo PDF do developer tự soạn, chạy PDF → clean → chunks → fixture
extraction → evidence → fixture embedding → retrieval → 5 loại học liệu → gate →
JSON/JSONL/Markdown. Có BKT/recommendation simulation và benchmark fixture riêng.
Output mới phải dùng đường dẫn chưa tồn tại; dữ liệu trong `data/exports/` được
Git ignore. `run_summary.json` ghi mode, failures và lý do chưa chạy bước real.

Các lệnh riêng: `dataset-validate`, `dataset-split`, `gold-validate`, `pdf-parse`,
`pdf-clean`, `pdf-chunk`, `knowledge-extract`, `embedding-build`, `retrieval-search`,
`content-generate`, `quality-evaluate`, `bkt-simulate`, `recommendation-generate`,
`benchmark-run`, `benchmark-evaluate`, `report-generate`. Mỗi lệnh có `--help`.
`benchmark-evaluate` áp human annotations vào saved predictions mà không chạy lại
inference; reviewer labels phải khớp prediction fingerprint và frozen rubric.

[Các lệnh cụ thể từng bước](../docs/ai/CLI_GUIDE.md) được kiểm thử bằng workflow
terminal và pytest, bao gồm từng loại học liệu, BKT, benchmark và export.

## Cấu hình model thật

Fixture mode không đọc key hoặc tải model. OpenAI lấy `OPENAI_API_KEY`; model mặc
định là `gpt-6.1-sol` và có thể ghi đè qua `EDUMIND_AI_LLM_MODEL`, timeout/retry qua provider
environment. `--mode real` và `--allow-paid-inference` là opt-in rõ ràng cho LLM.
Không commit credentials hoặc ghi chúng trong prompt. Smoke thật chỉ xác minh kết
nối/schema trên nguồn synthetic nhỏ, không phải benchmark chất lượng.

BGE cần extra `embedding`, existing local weights, `EDUMIND_BGE_LOCAL_PATH` và
`EDUMIND_BGE_REVISION` là pinned 40-hex commit. Extra này chưa được cài/kiểm định
trong venv lightweight. Adapter offline kiểm tra assets/dimension/tokenizer,
normalization và fingerprint; không tự tải model. Xem hướng dẫn real/CPU/GPU và
smoke tests trong [CLI guide](../docs/ai/CLI_GUIDE.md).

`AIConfig.from_env()` dành cho processing config; provider credentials tách riêng.
Không tự đọc `.env`. Các CLI stage hiện dùng AIConfig defaults; PDF chunk flags và
benchmark `pipeline_config` cung cấp override rõ ràng. Khi gọi Python API có thể
truyền `AIConfig.from_env()` hoặc model đã validate.

## Python API và schema

`PDFPipeline.run_input(source, document_input=...)` nhận bytes/Path và recorded
permission metadata. Các service nhận/trả Pydantic models; không cần API/database.

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core export-schemas --output ai_core/schemas --with-examples
```

Lệnh này tái sinh có chủ đích 30 schema và 12 fixture payload mẫu trong thư mục
generated contracts; khác với các lệnh processing dùng exclusive output.
Xem [integration contract](../docs/ai/INTEGRATION_CONTRACT.md) và
[AI handover](../docs/ai/AI_HANDOVER.md) cho producer/consumer, error cases,
versioning, pgvector protocol và transaction BKT.

## Nghiên cứu và giới hạn

- [Bàn giao 07: audit và fixture ngày 11/12/2026](../docs/ai/HANDOVER_07_REVIEW.md):
  395 offline tests pass, 3 model tests deselected; 46 tests mới và 3 UI probes.
  Có đề xuất contract và benchmark plan; không thay schema/threshold runtime.

- [Dataset protocol](../docs/ai/DATASET_PROTOCOL.md): import, quyền, hash và split.
- [PDF processing](../docs/ai/PDF_PROCESSING.md): raw/clean mapping và chunk budgets.
- [Evaluation protocol](../docs/ai/EVALUATION_PROTOCOL.md): gold, rubric, metrics.
- [Benchmark guide](../docs/ai/BENCHMARK_GUIDE.md): ba methods, raw traces, modes.
- [Research report](../research/reports/AI_RESEARCH_REPORT.md): Results hiện NOT YET EVALUATED.
- [Completion report](../docs/ai/PHAN_NHAT_HUY_COMPLETION_REPORT.md): checklist và evidence.

OCR engine chưa có; scan được đánh dấu needs_ocr. Layout nhiều cột/bảng/diagram và
heading heuristics cần human review. Semantic support/duplicate cần evaluator xác
nhận; threshold mặc định chưa calibrated. Source citation hợp lệ không đủ để chứng
minh correctness. Fixture pass không chứng minh hiệu quả trên tài liệu/người học thật.
