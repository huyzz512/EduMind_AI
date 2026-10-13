# Báo cáo kiểm chứng Phase 0 và nền tảng Phase 1

Ngày: 13/10/2026 (Asia/Saigon). Phạm vi kiểm chứng là package Data & AI
độc lập; chưa đánh giá chất lượng PDF processing hoặc suy luận AI.

## Inspection và phạm vi thay đổi

Workspace `D:\EduMind_AI` phù hợp, không nằm trong Start Menu. Trước lượt này
chỉ có `.gitignore` và `docs/IMPLEMENTATION_PLAN.md`; không có source ứng dụng,
root README, API contract, migrations hoặc `AGENTS.md`. Đã đọc master prompt,
kế hoạch hiện có và phần `word/document.xml` của bản thuyết minh trong Downloads.
Bản thuyết minh nằm ngoài repository, chưa có bản sao trong workspace.

Git đang ở `main`, chưa có commit. `origin` là repository người dùng đã liên kết.
Chỉ tạo tệp mới trong `ai_core/` và `docs/ai/`; các tệp có sẵn được giữ nguyên.
Không commit, push hoặc chọn quy trình nhánh khi nhóm chưa thống nhất.

## Module và thuật toán đã triển khai

| Module | Input → output | Phương pháp và giới hạn |
| --- | --- | --- |
| Dataset | `DatasetManifest` → `DataPreparationReport` | Duyệt metadata, nhóm theo SHA-256; báo hash trùng/dev-test leakage, quyền chưa xác minh/restricted, thiếu page count; chưa đọc PDF hoặc xác minh quyền |
| Config | Environment/mapping → `AIConfig` | Chỉ đọc `EDUMIND_AI_*`, validation budgets/limits; chưa gọi provider hoặc thực thi processing limits trong parser |
| Document contracts | JSON/Python data → Pydantic models | Giữ raw text, pages/blocks, offsets đối chiếu raw substring, timezone và processing config; schema validation không thay parser |
| Parser interface | `bytes`/`Path` + reference/config → `ParsedDocument` | Protocol và error codes; chưa có engine PyMuPDF |
| CLI | Manifest JSON → report; models → JSON Schema | Report metadata, exit codes rõ ràng, lỗi input không echo giá trị hoặc tên JSON field tùy ý |

Dataset counts dựa trên manifest entries; `total_known_pages` loại page count
chưa biết và có thể tính cả entries trùng hash. `parse_success_rate` bằng
`parsed / (parsed + failed + needs_ocr)`, loại pending; không có lượt thử là
`null`. Không có thuật toán splitting tự động hoặc kiểm tra near duplicates.

## Các tệp bàn giao

- Bốn tài liệu Phase 0: [kiến trúc](AI_ARCHITECTURE.md),
  [kế hoạch AI](AI_IMPLEMENTATION_PLAN.md), [contract tích hợp](INTEGRATION_CONTRACT.md),
  [dependency matrix](DEPENDENCIES.md).
- [README package](../../ai_core/README.md), [pyproject](../../ai_core/pyproject.toml),
  [.env.example](../../ai_core/.env.example),
  [snapshot dependency](../../ai_core/requirements-dev.lock).
- Package `ai_core/edumind_ai_core/`: config, contracts/base, contracts/dataset,
  contracts/documents, dataset/validation, parsing/interfaces và CLI `__main__`.
- Sáu JSON Schemas trong `ai_core/schemas/`, sinh từ các model hiện có.
- Bốn file pytest trong `ai_core/tests/`: dataset, document contracts, config, CLI.
- [Manifest rỗng](../../ai_core/examples/empty_manifest.json) và
  [report CLI thực tế](../../ai_core/examples/empty_manifest_report.json).

## Môi trường và kiểm thử thực tế

Đã tạo `.venv` tại workspace bằng CPython **3.13.12 AMD64**, không đổi Python
hệ thống, PATH, launcher, Docker hoặc WSL. Đã cài dependency cục bộ: Pydantic
2.14.1, pydantic-core 2.50.1, pytest 9.1.1 và setuptools 84.0.0. Snapshot gồm
dependency trực tiếp/gián tiếp đã cài; chưa là lock có hash cho mọi nền tảng.

Các lệnh chạy từ workspace bằng `.venv\Scripts\python.exe`:

| Lệnh | Kết quả |
| --- | --- |
| `-m pip install -e ".\ai_core[test]" pydantic==2.14.1 pytest==9.1.1` | Cài package/dependency thành công sau khi cài wheel pydantic-core phù hợp |
| `-m pip install --no-build-isolation --no-deps -e ai_core` | Build/cài editable thành công, không tải thêm dependency |
| `-m pip check` | `No broken requirements found.` |
| `-m pytest ai_core\tests -q` | **82 passed in 0.31s**, exit code 0 |
| `-m edumind_ai_core export-schemas --output ai_core\schemas` | Thành công; sáu schema JSON |
| `-m edumind_ai_core validate-manifest ai_core\examples\empty_manifest.json --output ai_core\examples\empty_manifest_report.json` | Thành công; `not_evaluated`, 0 entries, tỷ lệ parse `null` |

Tests kiểm tra quyền/metadata, duplicate/leakage, mẫu số thống kê, số nguyên
không chấp nhận bool, trang/block/order/source offsets, raw text tiếng Việt,
trang thiếu text, cảnh báo OCR, timestamp/config lineage, environment budgets,
CLI lỗi và JSON Schema snapshots. Fixtures đều là dữ liệu tự soạn dành cho
kiểm thử; chưa phải PDF, gold dataset hoặc inference.

Đã kiểm tra thêm tài liệu contract: 16 ví dụ JSON hợp lệ cú pháp, 5 ví dụ thuộc
schema đã triển khai vượt Pydantic validation. Các ví dụ contract còn lại chỉ
là đề xuất cho phase sau, chưa được coi là model hoặc thuật toán hoạt động.

Đã sửa các lỗi tìm thấy trong phát triển: trang thiếu raw text vẫn nhận blocks,
CLI echo tên JSON field tùy ý và vòng import giữa config/document contracts khi
thêm processing lineage. Các trường hợp này có test hoặc được bao phủ bởi
import/collection toàn bộ suite.

## Hạn chế và phối hợp tiếp theo

Không có PDF pilot hoặc gold dataset được thu thập trong bước này; mọi metric
PDF, extraction, retrieval, DQS, BKT và benchmark là **Chưa đánh giá**. Không tải
BGE-M3/PaddleOCR, gọi Gemini, kết nối database hoặc triển khai HTTP service.
Python >=3.11 là range khai báo; mới kiểm thử ở 3.13.12.

Đại cần cùng Huy chốt document ID/reference, quyền truy cập và việc cấp bytes/path,
job error/status mapping, contract version và quy trình Git trước tích hợp.
Repository/vector adapter, API, storage, migrations, frontend và deployment do
Đại triển khai. Các schema AI hiện tại là đề xuất nội bộ, chưa là contract sản phẩm
đã được hai thành viên phê duyệt.

Bước tiếp theo là triển khai adapter PyMuPDF độc lập theo Protocol với checksum
bytes, size/page limits, raw pages/blocks và diagnostics; kiểm thử PDF thật nhỏ
gồm tiếng Việt, nhiều trang, scan, rỗng/hỏng/password và layout hạn chế. Sau
parser mới triển khai cleaning có provenance và structure-aware chunking.
