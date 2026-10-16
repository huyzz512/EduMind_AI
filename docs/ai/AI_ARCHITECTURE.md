# Kiến trúc AI Core — trạng thái 16/10/2026

Python package độc lập của Phan Nhật Huy tại `ai_core/edumind_ai_core/`.
Schema source of truth: Pydantic models và [catalog](../../ai_core/edumind_ai_core/contracts/catalog.py).
Producer/consumer/fields/examples/errors/versioning:
[INTEGRATION_CONTRACT.md](INTEGRATION_CONTRACT.md).

## Module đã triển khai

| Module | Trách nhiệm |
| --- | --- |
| dataset | JSON/JSONL import, metadata/file/hash/rights validation, grouped split |
| parsing | PyMuPDF pages, raw blocks, offsets, metadata, diagnostics |
| cleaning / chunking | Bảo toàn raw, verified-noise removal, structure/paragraph/page budgets |
| knowledge / evidence | Versioned extraction prompt, concept aliases, source/span/reference/support checks |
| providers | Fixture và Gemini REST, structured-output parser, bounded retry/timeout/request bytes |
| embeddings | Explicit fixture encoder và lazy offline BGE-M3 adapter |
| retrieval | NumPy local store, vector protocol, ranked search, authorization-scope intersection, context budget |
| generation | Summary, flashcard, MCQ, mindmap data, practice-question typed candidates |
| quality | Schema/evidence hard gates, grounding/consistency/duplicates, coverage và DQS |
| bkt / recommendation | Bayesian update, isolated simulation, Hamilton 60/30/10 và fallback |
| evaluation | Gold/reviewer schema, leakage/source audit, denominator metrics, A/B/EduMind runner |
| cli | Stage commands, offline demo, exclusive processing exports và reports |

## Luồng dữ liệu và ranh giới

```mermaid
flowchart TD
  A[Đại: authorization, storage và processing job] --> B[DocumentInput và bytes/Path]
  B --> C[Huy: PDF parser → cleaner → source chunks]
  C --> D[Huy: extraction → concept normalization → evidence]
  C --> E[Huy: embedding → vector repository protocol]
  E --> F[Huy: scoped retrieval và RAG context]
  D --> G[Huy: structured content generation]
  F --> G
  G --> H[Huy: hard validation → Quality Gate và DQS]
  H --> I[Đại: persistence và accepted-content serving]
  I --> J[Đại: Quiz Engine → BKTObservation]
  J --> K[Huy: BKT update và recommendation]
  K --> I
  C --> L[Huy: gold evaluation và benchmark reports]
  H --> L
```

Các service không gọi REST/backend của Đại và không tạo database schema. Caller
truyền allowed_document_ids đáng tin; AI lấy giao filter và kiểm tra lại source.
LocalVectorStore hỗ trợ phát triển; Đại triển khai VectorStoreProtocol cho pgvector.
API, frontend, Quiz Session, transactions, authentication, storage, deployment và
infrastructure logging thuộc Đại.

## Source lineage và bất biến

Raw text giữ theo trang/block. Cleaned text không dùng lại raw offsets khi mapping
đã đổi; unknown giữ page/block provenance nhưng không giả exact span. SourceChunk
gắn source/config/parser/cleaner/chunker/tokenizer versions, stable ID và content
hash. Evidence quote được đối chiếu text/span thực. Gold references còn đối chiếu
parsed document hash/page. Pages one-based, character offsets half-open.

Artifact lineage giữ dataset/pipeline/model/prompt/mode. Model/vector metadata giữ
dimension, normalization, metric, revision/fingerprint; không trộn index/mode khác.
BKT parameter/threshold/policy version tách khỏi schema version. Serving candidate
và storing validation report là hai hành động riêng; chỉ accepted được dùng cho
recommendation.

## Provider, ngân sách và nghiên cứu

Gemini adapter không tải key ở import, không sửa JSON lỗi và không coi model tự
khai confidence là xác suất đã calibrated. Có timeout/retry bounded, error classes,
request byte ceiling và usage khi provider trả. BGE lazy loader cần local assets
đã được phê duyệt, pinned revision, CPU float32/GPU configuration; không tự tải.

CLI default fixture mode ghi rõ fixture_test; BKT simulation ghi simulated_test.
Real CLI LLM cần flag cho paid inference. Benchmark còn kiểm tra mode provider và
embedding, split/hash/permission, logical-call ceiling, raw predictions/traces,
latency và known token usage. Không suy diễn API cost nếu chưa có verified prices.

Quality Gate hard validation trước scoring. DQS đúng sáu trọng số gốc và chỉ có
khi đủ components. Grounding/semantic equivalence uncertain cần review. Gold
Correctness và Concept Coverage dùng reviewed labels riêng, không dùng output LLM
chưa xác minh. Coverage tự động trong gate là extracted-concept scope, khác gold.

## Mức kiểm chứng hiện có

296 tests đạt, 2 opt-in smoke tests skip trong default suite. PDF fixture thực và
thuật toán chạy local; Gemini transport và BGE loader được inject trong unit tests.
Real Gemini E2E smoke đã pass qua extraction, fixture retrieval, summary và gate với
`gemini-3.5-flash-lite`; artifact `needs_review` đúng policy. Chưa có real BGE, pilot
corpus, human gold hay learner efficacy study. Không thay thế
production authentication/transaction hoặc chứng minh research targets bằng fixture.

OCR engine chưa triển khai; detector trả needs_ocr/ocr_unavailable. Layout và
heading heuristics giữ warnings. Tài liệu [handover](AI_HANDOVER.md) ghi chính xác
những bước Đại và người dùng cần tiếp nhận.
