# EduMind AI Core — Phase 0 và phần đầu Phase 1

Package độc lập thuộc phạm vi Data & AI của Phan Nhật Huy. Hiện có schema
Pydantic v2, cấu hình environment, kiểm tra metadata manifest, export JSON Schema
và interface parser. Chưa có parser PyMuPDF, cleaning/chunking, OCR, embedding,
LLM, Quality Gate hoặc BKT thực tế.

Các schema `0.1.0` là contract nội bộ AI đề xuất để thảo luận với Phạm Quốc Đại.
Không phải REST contract, database schema hay migration đã thống nhất.

## Chạy trên Windows

Từ `D:\EduMind_AI`, dùng interpreter thật để tạo môi trường riêng nếu chưa có:

```powershell
& 'C:\Users\nhath\AppData\Local\Programs\Python\Python313\python.exe' -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -e '.\ai_core[test]'
& '.\.venv\Scripts\python.exe' -m pytest ai_core\tests -q
```

Máy khác dùng Python >=3.11. Phiên bản đã kiểm thử ở máy này được ghi trong
[DEPENDENCIES.md](../docs/ai/DEPENDENCIES.md); chưa suy ra toàn bộ stack AI
tương thích chỉ từ việc bộ khung chạy trên Python 3.13.

Khi đã có `requirements-dev.lock`, cài bản dependency đã chốt trên máy này:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r ai_core\requirements-dev.lock
& '.\.venv\Scripts\python.exe' -m pip install --no-build-isolation --no-deps -e ai_core
```

## Cấu hình

`AIConfig.from_env()` đọc các biến `EDUMIND_AI_*`; có thể truyền mapping riêng
để kiểm thử. `.env.example` mô tả giá trị mặc định đề xuất. Package không tự đọc
file `.env`, tự gọi API, tải model hoặc kích hoạt OCR. Cấu hình sai bị từ chối;
overlap phải nhỏ hơn chunk size, timeout dương và retry giới hạn 0–5. Tên model
trong config chưa xác nhận quyền truy cập provider hay khả dụng inference.

## Manifest và JSON Schema

```powershell
& '.\.venv\Scripts\python.exe' -m edumind_ai_core validate-manifest ai_core\examples\empty_manifest.json
& '.\.venv\Scripts\python.exe' -m edumind_ai_core export-schemas --output ai_core\schemas
```

Ví dụ manifest trống biểu diễn dataset chưa thu thập. `documents=[]` trả về
`not_evaluated`, `parse_success_rate=null`. Mã thoát CLI: `0` không có lỗi
metadata mức error (vẫn có thể có warning hoặc chưa đánh giá), `1` có lỗi
metadata như tài liệu restricted hoặc trùng hash giữa development/test,
`2` JSON/schema/I/O không hợp lệ. Mã `0` không xác nhận quyền sử dụng tài liệu.

Manifest cần ID, title, source, reference local/storage, SHA-256, language,
domain, topic. `page_count` có thể chưa biết; `permission_status` mặc định
`unverified`. Người chuẩn bị dataset ghi license hoặc permission evidence khi
đánh dấu `permitted`; validator không tự diễn giải license hoặc xác thực nguồn.
Không đưa PDF chưa được phép công bố hoặc metadata riêng tư vào Git.

```python
from edumind_ai_core.dataset import load_dataset_manifest, validate_dataset_manifest

manifest = load_dataset_manifest("ai_core/examples/empty_manifest.json")
report = validate_dataset_manifest(manifest)
print(report.model_dump_json(indent=2))
```

Validator duyệt metadata O(n), gom nhóm hash để phát hiện bản ghi trùng và hash
xuất hiện ở cả development/test. Chỉ cộng số trang đã biết. Tỷ lệ parse là số
bản ghi `parsed` chia số bản ghi `parsed + failed + needs_ocr`, loại `pending`.
Không có lượt thử thì metric là `null`. Các số này là metadata do caller khai
báo; chưa kiểm tra bytes PDF, số trang thực hoặc near duplicate.

## Interface parser

`DocumentParser.parse(source: bytes | Path, *, reference: DocumentReference,
config: AIConfig) -> ParsedDocument` là Protocol để triển khai adapter PyMuPDF
ở bước tiếp theo. Đại giải quyết storage reference và quyền truy cập trước khi
gọi; Huy giữ raw text, thứ tự trang và diagnostics. Offset dùng chỉ số ký tự
Python `[raw_start, raw_end)` trên raw text của trang; để `null` khi chưa biết.
Trang không có text cần `needs_ocr`; text OCR có warning `ocr_unverified`.
Lỗi parser truyền `ParserErrorCode`, không biến PDF lỗi thành kết quả thành công.

Xem [kiến trúc AI](../docs/ai/AI_ARCHITECTURE.md),
[kế hoạch AI](../docs/ai/AI_IMPLEMENTATION_PLAN.md) và
[đề xuất tích hợp](../docs/ai/INTEGRATION_CONTRACT.md).
