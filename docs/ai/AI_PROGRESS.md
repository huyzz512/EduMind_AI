# Tiến độ AI Core — Phan Nhật Huy

Cập nhật 16/10/2026 (Asia/Saigon). Source kiểm chứng tại workspace `D:\EduMind_AI`.
Chi tiết nghiệm thu: [PHAN_NHAT_HUY_COMPLETION_REPORT.md](PHAN_NHAT_HUY_COMPLETION_REPORT.md).

## Trạng thái hiện tại

Phần còn thiếu trong super prompt đã được hoàn thiện ở mức AI Core Engineering:
gold/evaluation, baseline benchmark, CLI demo, contracts/schema exports và hồ sơ
research/handover. Checklist Phần 15 có **24/24 deliverables được triển khai/tài liệu
hóa** và kiểm thử offline phù hợp. Không có tuyên bố real-model/target-corpus
validation hoặc hoàn thành production integration.

| Nhóm | Trạng thái engineering | Kiểm chứng / giới hạn |
| --- | --- | --- |
| Dataset/PDF/clean/chunk/source | Implemented + Verified | PDF fixture thực, JSON/JSONL/hash/rights/split; OCR engine chưa có |
| Knowledge/evidence/providers | Implemented + Verified | Adapter/fixture và real Gemini E2E smoke với gemini-3.5-flash-lite đã pass đến Quality Gate |
| Embedding/local vectors/RAG | Implemented + adapter/local Verified | Không real BGE inference; pgvector Đại tích hợp |
| 5 generators/Quality Gate/DQS | Implemented + fixture Verified | Default thresholds uncalibrated; semantic uncertain cần review |
| BKT/recommendation | Implemented + math/simulation Verified | Parameters assumed; chưa learner study |
| Gold/metrics/benchmark/review | Implemented + labelled-fixture Verified | Frozen gold/source/rubric/prediction checks; chưa human corpus |
| CLI + schema/contracts | Implemented + Verified offline | 30 schema, 12 examples; stage commands và terminal demo |
| Research/handover/completion docs | Hoàn thiện | Research Results ghi NOT YET EVALUATED |

## Kiểm chứng gần nhất

- Full suite: **296 passed, 0 failed, 2 skipped** (298 tests).
- Default-suite skips: optional real BGE-M3 CPU và opt-in real Gemini extraction smoke.
- Real Gemini smoke đã chạy extraction v2, fixture retrieval, real summary và Quality
  Gate với `gemini-3.5-flash-lite` ngày 16/10/2026. Extraction valid 3/3 units và
  3/3 evidence; summary không có hard failure nhưng `needs_review` vì 1/4 grounding
  claims chưa có independent evaluator và threshold chưa calibrated.
- Baseline lúc bắt đầu lượt tiếp tục: 255 passed, 1 skipped; giữ regression nền tảng.
- `pip check`: No broken requirements found.
- CPython3.13.12 AMD64, PyMuPDF1.28.2, NumPy2.5.4, Pydantic2.14.1, pytest9.1.1.
- Terminal: `python -m edumind_ai_core demo --output data/exports/offline-20261016-final`
  exit 0; 5 candidates, 5 fixture-gate accepted, 0 generation failures.
- Fixture benchmark: A/B/EduMind, 4 logical provider calls, 0 errors; raw traces và
  JSON/CSV/Markdown outputs giữ trong ignored exports.
- Từng stage CLI, cả 5 artifact types, gold quote audit, labelled retrieval metrics,
  saved-prediction human evaluation và stale-label rejection được test.
- 17 Markdown files/14 PowerShell code blocks đã kiểm tra: 0 missing local links,
  0 PowerShell syntax errors. Các lệnh real là opt-in template chưa thực thi.
- Output synthetic/fixture/simulation không được coi research gold hoặc performance.

## Commit/push theo từng nhóm

Mỗi nhóm dưới đây đã được commit rồi push ngay, trước khi làm nhóm tiếp theo:

| Commit | Nhóm | Full-suite snapshot |
| --- | --- | --- |
| `7762528` | Gold annotation contracts và explicit-denominator metrics | 266 passed / 1 skipped |
| `8e79752` | A/B/EduMind benchmark runner và reports | 270 passed / 1 skipped |
| `c5cb8b7` | Stage CLI, demo và fixture MCQ/mindmap IDs | 275 passed / 1 skipped |
| `1b644b6` | Negative quality tests, source-verified gold, real-provider opt-ins | 291 passed / 2 skipped |
| `fd180f2` | DocumentInput, 30 schemas, 12 payloads, integration contract | 294 passed / 2 skipped |
| `aaec740` | Human labels gắn actual prediction fingerprint/rubric | 294 passed / 2 skipped |
| `18f3d83` | Saved-run evaluation không gọi lại inference | 294 passed / 2 skipped |

Commit tài liệu cuối cập nhật README/architecture/dependencies, research report,
completion report và handover; xem Git log cho hash của chính commit đó.

## Điều kiện bên ngoài còn chờ

1. Corpus PDF hợp pháp và permission decisions, development/test split đã review.
2. Human reviewers/gold labels và rubric; calibrate gate/semantic/BKT trên development.
3. Phê duyệt ngân sách/phạm vi trước khi chạy Gemini benchmark nhiều request.
4. Approved local BGE weights, pinned revision, optional runtime và máy đủ tài nguyên.
5. Đại tích hợp storage/API/jobs/pgvector/persistence/transactions/auth/UI/deployment.

Không tự gọi paid API, tải model lớn hay sửa phần code của Đại trong lượt này.
Next step khi đủ điều kiện: real smoke → development calibration → frozen test
benchmark → human review trên saved predictions → staging integration với Đại.
Không cần làm lại modules đã có; đọc completion report, kiểm tra Git/test trước
lượt tiếp tục.
