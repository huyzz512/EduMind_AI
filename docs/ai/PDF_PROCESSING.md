# PDF Processing và Source Traceability

Phạm vi của Phan Nhật Huy: parser, cleaning và chunking độc lập. Mã nguồn nằm
trong `ai_core/edumind_ai_core/{parsing,cleaning,chunking}`, contract
`contracts/source.py` và service `pipeline.py`. Không có endpoint, storage
service, job queue hoặc database dùng chung trong module này.

## Parser thực tế

`PyMuPDFParser.parse(source: bytes | Path, *, reference: DocumentReference,
config: AIConfig) -> ParsedDocument` mở PDF bằng PyMuPDF. Caller phải kiểm tra
quyền và giải quyết storage thành bytes/local path trước khi gọi. Parser không
tải URL, không tự suy luận quyền sử dụng và không nhận password.

Parser kiểm tra byte limit, signature PDF, SHA-256 theo reference, PDF hợp lệ,
password và page limit. File path được đọc tối đa `max_document_bytes + 1`
để tránh file lớn hoặc tăng kích thước sau kiểm tra ban đầu. Lỗi dùng enum
`empty_input`, `invalid_pdf`, `encrypted_pdf`, `too_large`, `page_limit`,
`io_error`, `hash_mismatch`, `dependency_unavailable`, `ocr_unavailable`;
không đưa đường dẫn hoặc text của tài liệu vào thông điệp lỗi.

`parse_with_metadata(...) -> PDFParseResult` cung cấp thêm `metadata`,
`page_rotations`, `coordinate_system` và `parsed_document`. Contract
`ParsedDocument` phiên bản 0.1.0 hiện có được giữ nguyên.

Raw text của mỗi trang là phép nối nguyên văn các text block MuPDF theo thứ tự
content stream (`sort=False`). Đó là biểu diễn raw extraction của parser,
không phải cam kết thứ tự đọc tự nhiên của tài liệu. Parser giữ cả block,
one-based page number, bounding box và offset exact trên raw text của trang.
Bounding box dùng points, gốc trên trái, hệ tọa độ trang chưa xoay theo PyMuPDF.
Không có text dùng `needs_ocr=true`, `extraction_method=none`; trang trắng và
trang scan được phân biệt bằng warning, không tự sinh văn bản.

OCR chưa được triển khai. Khi trang không có text và `ocr_enabled=true`,
parser trả lỗi `ocr_unavailable`; khi tắt OCR, trả diagnostics và tiếp tục
giữ các trang có text. Không cài Tesseract/Paddle hoặc tải mô hình tự động.

Warnings bảo thủ: reading order chưa kiểm chứng khi có nhiều text line,
possible multi-column khi các line box tách ngang nhưng giao nhau theo trục
dọc, image chưa được mô tả, vector drawing có thể là bảng/đồ thị chưa được
diễn giải, trang xoay và PDF được MuPDF sửa. Đây là phát hiện rủi ro bằng
heuristic, không là bộ nhận dạng bảng/cột hoàn chỉnh. MuPDF có thể tự sửa
PDF lỗi nhẹ; khi đó output có `pdf_repaired_by_mupdf`.

Tham khảo API chính thức:
[Page](https://pymupdf.readthedocs.io/en/latest/page.html),
[Document](https://pymupdf.readthedocs.io/en/latest/document.html).

## Cleaning bảo toàn nguồn

`TextCleaner.clean(parsed, *, verified_noise_block_ids=()) -> CleanDocument`:

- NFC Unicode, newline CRLF/CR về LF và whitespace trong mỗi line.
- Giữ các paragraph break; không xóa dấu tiếng Việt hoặc nối từ tùy tiện.
- Giữ `parsed_document`, raw text của trang và raw text của từng block.
- Phát hiện header/footer lặp ở block đầu/cuối trang, chỉ xuất suggestion.
- Phát hiện paragraph lặp, chỉ xuất diagnostic.
- Chỉ xóa block có ID nằm trong danh sách đã được caller xác minh.

Text xuất hiện nhiều lần có thể là nội dung giảng dạy cần thiết. Tần suất
không đủ để tự xóa. IDs xác minh không tồn tại bị từ chối. Model cleaned
kiểm tra raw pages/text/block order còn nguyên, chỉ thiếu block đã được xác
minh và cleaned page text khớp các cleaned block theo thứ tự.

Mapping exact được giữ nếu cleaned block là một đoạn liên tiếp của raw block
chỉ bỏ boundary whitespace. Khi NFC hoặc whitespace nội bộ thay đổi vị trí,
`mapping_status=unknown`, `raw_start/raw_end=null` và warning được giữ.
Không lấy offset cũ gán vào văn bản đã biến đổi. Với mapping unknown,
downstream còn document/page/block provenance nhưng không được tuyên bố
quote có raw character span exact. Hiện chưa có mapping từng ký tự qua NFC.

## Structure-aware chunking

`StructureAwareChunker.chunk(cleaned, *, config=ChunkConfig(...))` trả tuple
`SourceChunk`. Chunker giữ paragraph nguyên khi phù hợp budget, chia block
lớn theo word boundary, cho phép chunk qua nhiều trang và giữ heading/section
dạng numbered heading, Markdown heading, Chương/Chapter hoặc chữ hoa ngắn.
Heading detection là heuristic trên text; chưa dùng font/style classifier.

`ChunkConfig` gồm `chunk_size`, `chunk_overlap`, `min_chunk_size`,
`max_chunk_size`. Require `min <= size <= max`, `overlap < size`. Size/max là
hard budget theo `whitespace-v1`. Minimum là mục tiêu mềm: heading boundary
hoặc đoạn cuối nhỏ được giữ lại kèm warning để bảo toàn nội dung. Overlap
dùng suffix tối đa số word cấu hình; có thể giảm về 0 để giữ nguyên một
paragraph có thể vừa một chunk. Không duplicate paragraph bằng heuristic.

Tokenizer `whitespace-v1` đếm các đoạn `\S+`, dùng module
`chunking/tokenizer.py`. `token_count` là word budget tái lập được, không phải
số token Gemini hoặc BGE-M3. Adapter mô hình phải thực hiện truncation/token
budget riêng bằng tokenizer thật và ghi rõ giới hạn tương ứng.

Mỗi chunk có ID, document, text, heading/section, page range, source block IDs,
source spans, index, token count, dataset/pipeline/parser/chunker/tokenizer
versions, content hash và warnings. Chunk model kiểm tra usable text, IDs
nguồn không rỗng/không trùng, page range, exact count/hash và span thuộc chunk.

ID `chunk-<128-bit digest>` được tạo từ document ID, source hash,
dataset/pipeline/parser/cleaner/chunker/tokenizer version, cleaning removals,
chunk config, chunk index và text. Cùng dữ liệu/cấu hình/version sinh ID giống
nhau; thay cấu hình/version tạo ID khác ngay cả khi text tình cờ giống.

`SourceSpan` dùng Python character offsets half-open `[start,end)`, không
phải UTF-8 byte offsets. `raw_start/raw_end` trên raw page;
`chunk_start/chunk_end` trên chunk text. Span exact được emit cho từng piece
khi mapping exact. Separator `\n\n` được chèn giữa piece không có raw span.
Span unknown do caller cung cấp không được dùng như bằng chứng exact.

## Service gọi độc lập

```python
from hashlib import sha256
from pathlib import Path

from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.documents import DocumentReference
from edumind_ai_core.pipeline import PDFPipeline

path = Path("approved-source.pdf")
data = path.read_bytes()  # caller thực hiện storage/rights policy
reference = DocumentReference(
    document_id="approved-source",
    source_ref="caller-local-input",
    sha256=sha256(data).hexdigest(),
    dataset_version="development-v1",
)
result = PDFPipeline(AIConfig()).run(data, reference=reference)
print(result.model_dump_json(indent=2))
```

Ví dụ là Python API, cần cung cấp file được phép dùng. CLI do package chính
tài liệu hóa trong `ai_core/README.md`; module này không tự ghi kết quả lên
file của người dùng. Raw metadata có thể chứa thông tin riêng tư; caller
quyết định nơi lưu và phạm vi truy cập.

## Kiểm chứng và giới hạn

Lệnh kiểm chứng thực tế trên workspace Windows `.venv`:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest ai_core/tests/test_pdf_pipeline.py ai_core/tests/test_dataset_files.py ai_core/tests/test_document_contracts.py ai_core/tests/test_dataset.py ai_core/tests/test_config.py ai_core/tests/test_cli.py -q
```

Kết quả tại bước bàn giao Phase 1: **117 passed** gồm 82 regression cũ và
35 test mới cho PDF/dataset. PDF fixture được sinh bằng PyMuPDF từ nội dung
do developer định nghĩa. HTML font hỗ trợ tiếng Việt là font có sẵn trong
MuPDF; không sao chép font/tài liệu người dùng vào repository. Test bao gồm
PDF một/nhiều trang, tiếng Việt, blank/scan, file hỏng/password, heading,
header/footer lặp, source mapping, chunk qua trang, overlap, limits và
duplicate file. Đây là kiểm chứng engineering trên fixture thực ở dạng PDF.
Chưa đánh giá chất lượng parser/chunker trên corpus mục tiêu có nhãn người.
