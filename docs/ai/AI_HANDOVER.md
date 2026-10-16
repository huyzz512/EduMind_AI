# AI Core handover — Phan Nhật Huy → Phạm Quốc Đại

Ngày 16/10/2026. Có thể bắt đầu tích hợp các service Python độc lập. Runtime
production và kiểm định model thật cần thực hiện thêm trước khi đưa vào sử dụng.

## Tài sản bàn giao

- `ai_core/edumind_ai_core/`: algorithms/services và CLI không phụ thuộc backend.
- `ai_core/schemas/`: 30 schema Pydantic-generated, 12 validated JSON examples.
- `ai_core/tests/`: offline regression và opt-in real smoke tests.
- `docs/ai/CLI_GUIDE.md`: các lệnh từng module và demo PDF-to-content.
- `docs/ai/INTEGRATION_CONTRACT.md`: đủ 12 required contracts, types/rules/examples/errors.
- `docs/ai/EVALUATION_PROTOCOL.md`, `BENCHMARK_GUIDE.md`: gold/metric/runner.
- `research/reports/AI_RESEARCH_REPORT.md`: report đủ 12 phần; research results chưa đo.
- `PHAN_NHAT_HUY_COMPLETION_REPORT.md`: checklist/evidence và external prerequisites.

## Cách Đại nối

1. Cài AI package vào worker environment đã được nhóm kiểm tra. Đừng gộp model
   runtime nặng vào web process khi chưa đo memory/concurrency.
2. Validate user/tenant authorization, recorded source permissions và bytes/hash.
   Materialize file từ storage thành bytes/Path, tạo DocumentInput rồi gọi
   `PDFPipeline.run_input`; lưu raw/clean/chunks và warnings theo version.
3. Tạo provider/config từ secret store do backend quản lý. Gọi extraction, lưu
   unit/evidence và status; giữ review queue cho uncertain claims.
4. Triển khai VectorStoreProtocol cho pgvector; lưu model revision/fingerprint,
   dimension/normalization/metric/mode. Scope document/concept áp dụng cả ở DB và
   context builder; allowed_document_ids lấy từ authorization layer.
5. Generate typed candidates từ valid units và RAGContext; gọi QualityGateService.
   Lưu candidate và QualityGateResult độc lập; chỉ accepted được phục vụ theo
   evaluator/threshold version được nhóm phê duyệt.
6. Quiz Engine phát BKTObservation với unique observation_id/primary concept.
   Load current mastery và gọi BKTService.update. Lưu answer/observation/mastery
   trong transaction có idempotency; retry không được update mastery hai lần.
7. RecommendationService nhận approved pool và mastery mapping; trả actual counts,
   IDs và fallback. Đại tạo Quiz Session, UI và scheduling ở tầng sản phẩm.
8. Map ParserError/AICoreError/ValidationError thành job state và safe API error.
   Không trả raw document text, credentials/provider body hay local path trong lỗi.

## Integration tests Đại cần chạy

Upload/storage/hash → worker → persistence/readback; tenant/document isolation;
pgvector model metadata/filter parity với LocalVectorStore; retry/idempotency;
accepted-only serving; quiz answer/mastery atomicity; source version migration;
timeout/resource limits; BGE staging smoke và Gemini staging ngoài smoke synthetic
nhỏ đã pass. Đây chưa là test tích hợp đầy đủ trong workspace AI-only.

## Điều kiện cần người dùng/nhóm cung cấp

PDF corpus hợp pháp và permission decisions; human reviewers/gold rubric/labels;
quyền gọi Gemini cùng ngân sách; quyền chuẩn bị local BGE weights/runtime phù hợp;
review contract/API/database mappings; chốt tham số/threshold sau calibration.
AI Core không tự giả lập những điều kiện này thành nghiệm thu thực nghiệm.

## Kiểm chứng hiện tại

Default suite: 296 passed, 2 skipped (opt-in real Gemini/BGE); real Gemini E2E smoke
đã pass đến Quality Gate với `gemini-3.5-flash-lite`, kết quả `needs_review` không có
hard failure. Python3.13 Windows/lightweight dependencies
đã được kiểm tra; pip check sạch. PDF synthetic và algorithms chạy thật. Provider
inference trong default tests là fixture/injected. OCR, target-corpus benchmark,
human correctness, deployment và learner efficacy chưa được kiểm chứng.

Lệnh chạy: xem [CLI_GUIDE.md](CLI_GUIDE.md). Demo artifacts trong ignored
`data/exports/offline-20261016-final`; có thể tái sinh vào đường dẫn mới. Các file
schema/example committed là fixture công khai do developer soạn, không chứa dataset
người dùng, key hoặc learner PII.
