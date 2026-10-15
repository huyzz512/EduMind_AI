# Dataset Import, Validation và Split Protocol

Các module hiện có `contracts/dataset.py` và `dataset/validation.py` giữ
nguyên hành vi metadata validation. Module mới `dataset/files.py` bổ sung
import JSON/JSONL và kiểm chứng file thật; `dataset/splitting.py` bổ sung split
document group tái lập. Không có storage service hoặc database sản phẩm.

## Manifest và import

JSON dùng envelope `DatasetManifest` phiên bản 0.1.0:

```json
{
  "schema_version": "0.1.0",
  "dataset_version": "development-v1",
  "documents": [
    {
      "document_id": "synthetic-network-notes",
      "title": "Developer-authored network notes",
      "source": "developer-generated synthetic content",
      "permission_status": "permitted",
      "permission_evidence": "explicit developer-authored fixture decision",
      "local_reference": "network-notes.pdf",
      "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "language": "vi",
      "domain": "computer-science",
      "topic": "networks"
    }
  ]
}
```

Hash 0 trong ví dụ là placeholder; workflow thật phải tính SHA-256 từ bytes
và không dùng ví dụ này làm dataset đã xác minh. Topic/domain là label do
người chuẩn bị dataset cung cấp; thống kê không suy đoán nhãn bằng LLM.

JSONL gồm một object `DatasetDocument` trên mỗi nonblank line. Caller phải
truyền `dataset_version` vì JSONL records không mang envelope version.

`load_dataset_file(path, *, dataset_version=None) -> DatasetImportResult`
đọc UTF-8/UTF-8 BOM, validate envelope và từng record. Envelope sai/JSON
document sai hoàn toàn gây lỗi; từng record sai schema hoặc duplicate ID
được trả bằng `invalid_records` với record/line number và error codes, không
echo nội dung riêng tư. Record hợp lệ được giữ trong manifest. Số record
không hợp lệ phải giữ trong báo cáo, không được chỉ báo tập đã import.

## Quyền và file validation

`DatasetFileValidator(config=None).validate(manifest, *, base_directory=Path,
invalid_records=()) -> DatasetFileReport` kiểm tra file được materialize trong
dataset root caller chỉ định. Absolute/relative paths được resolve; path
ra ngoài root, kể cả symlink đã resolve, bị từ chối. Storage reference chưa
được materialize trả `needs_review`; AI Core không tự tải nguồn.

Quyền mặc định `unverified`. Chỉ record có `permission_status=permitted`
và license/permission evidence theo schema mới được mở để hash/parse.
`unverified` trả `permission_unknown`, `restricted` trả `invalid`, cả hai
skip processing. License text/URL không tự biến thành permission decision.
Validator ghi lại quyết định caller, không xác minh pháp lý license và
không tự nhận dữ liệu có bản quyền là được phép sử dụng.

File được checksum SHA-256 streaming bằng `compute_file_sha256`, giới hạn
byte theo AIConfig, đối chiếu hash khai báo, sau đó parser xác minh PDF và
số trang thật. Parser có thể yêu cầu review OCR/layout. `page_count` khác
metadata là invalid. Missing/corrupt/password/page-limit có lỗi cụ thể.

Các status trong report:

| Status | Ý nghĩa |
| --- | --- |
| valid | Có quyền đã được ghi nhận, hash/page/PDF checks đạt và không có warning |
| invalid | Schema/metadata/hash/count/path/file/rights restriction không hợp lệ |
| duplicate | File có hash thật trùng với record khác, không có lỗi fatal riêng |
| permission_unknown | Quyền chưa xác minh; file chưa được xử lý |
| parsing_failed | Parser có lỗi, giữ code nguyên nhân |
| needs_review | Cần materialize storage, OCR hoặc review layout/repair diagnostics |

Một status chính không thay thế issue list. Duplicate group báo mọi record
có cùng actual hash đã đo, kể cả record có hash khai báo sai; record sai vẫn
giữ `invalid`. Report gồm topic counts, total documents (kể cả invalid import
records), status counts, total verified pages, hash/pages/byte count thực,
rights status và duplicate groups. Số trang được cộng theo record đã đọc
page count, kể cả record duplicate; không gọi là unique-page count.

File validation là `evaluation_type=file_validation`; không có correctness,
grounding score hoặc tuyên bố đạt research benchmark từ bước này.

## Development/test split và chống leakage

`split_dataset(manifest, *, test_fraction=0.2, seed=0,
reviewed_group_ids=None)` tạo manifest mới và giữ nguyên manifest đầu vào.
Groups gồm document có cùng SHA-256 khai báo và group chapter/near-duplicate
đã được caller review. Union-find gộp các nhóm giao nhau thành connected
components. Mọi document trong một component cùng split.

Thứ tự records không ảnh hưởng assignment. Mỗi group được fingerprint từ
tập source hash; SHA-256 của seed/group fingerprint quyết định test hoặc
development theo `test_fraction`. Fraction là xác suất mục tiêu trên group,
không bảo đảm đúng tỷ lệ document khi corpus nhỏ hoặc group lớn. Seed và
method/fraction được ghi trong manifest. Không tự biến normalized similarity
cao thành xác nhận semantic duplicate.

`find_group_leakage(manifest, reviewed_group_ids=...)` báo exact hash hoặc
reviewed group xuất hiện ở cả development/test. Metadata validator cũ vẫn
phát hiện `split_hash_leakage`. Các công cụ này không chứng minh không có
gần trùng nếu không cung cấp group đã review; phải kiểm tra chapter nguồn,
normalized content và annotations trước đóng băng test set.

Protocol nghiên cứu: chỉ tune prompt/threshold trên development; đóng băng
test source hashes, split config, parser/chunker/model versions; tránh cả
chunk/question cùng nguồn hoặc gần trùng qua hai tập. Gold human annotation
phải ghi trạng thái và annotator độc lập; output LLM chưa xác minh không là
gold. Synthetic fixture chỉ kiểm thử workflow/evaluator, không là dataset
nghiên cứu thật.

## Python API

```python
from pathlib import Path

from edumind_ai_core.dataset.files import DatasetFileValidator, load_dataset_file
from edumind_ai_core.dataset.splitting import find_group_leakage, split_dataset

loaded = load_dataset_file("manifest.json")
report = DatasetFileValidator().validate(
    loaded.manifest,
    base_directory=Path("approved-dataset"),
    invalid_records=loaded.invalid_records,
)
split = split_dataset(loaded.manifest, seed=42, test_fraction=0.2)
leakage = find_group_leakage(split)
print(report.model_dump_json(indent=2))
```

Caller phải xử lý report errors/rights review trước extraction hoặc research.
Không tự ghi PDF gốc, secrets, metadata riêng tư hoặc quyền công bố chưa rõ
vào Git. Phạm Quốc Đại cung cấp authorization, storage materialization,
processing job và persistence khi tích hợp; Huy cung cấp models/report/logic.

## Kiểm chứng

`ai_core/tests/test_dataset_files.py` kiểm thử JSON/JSONL, malformed records,
unknown schema, actual streamed hash/size limit, PDF pages, duplicates,
quyền unknown/restricted, storage/missing/corrupt/blank/count mismatch/path
escape, topic/status statistics, deterministic grouped split và leakage.
Kết hợp PDF tests có **35 new tests passed** tại bước bàn giao, cùng toàn bộ
82 regression hiện có đạt **117 passed**. Chưa có corpus thật được phép dùng,
annotation hoặc benchmark nghiên cứu ở module này.
