# Fixture bàn giao 07

Tất cả nội dung tự soạn, chỉ dùng offline. Không chứa PDF riêng tư, learner thật
hoặc model output thật. [Báo cáo và lệnh chạy](../../../../docs/ai/HANDOVER_07_REVIEW.md).

| File | Contract trong payload / expected result |
| --- | --- |
| `pdf_manifest.json`, 5 `.pdf` | PDF hash/quyền; needs_ocr, extraction_method, confidence chưa đo |
| `source_cases.json` | ParsedDocument, SourceChunk, EvidenceDraft; raw/cross-page/Unicode/quote lặp/unknown |
| `concept_cases.json` | Concept registry + query metadata; alias mơ hồ và homonym limitation |
| `learning_cases.json` | PreparationOutput V2, Artifact V2, SourceChunk; public/private, source thiếu/cũ, reviewer thiếu, claim unsupported |
| `compact_cases.json` | Wire response của adapter, gồm dữ liệu cố tình sai; không phải Core contract |
| `proposal_examples.json` | Draft thiết kế, không được runtime phục vụ; acceptance cases tương lai chưa implemented |

Envelope `fixture_version/mode/cases/expected` là metadata kiểm thử, không gửi
nguyên envelope vào Core. Các payload lồng nhau được test bằng Pydantic runtime
hiện hành. Negative schema/transport inputs được ghi rõ; gate reject có thể là
payload hợp lệ về schema nhưng sai provenance hoặc thiếu support.

`source_cases` chứa raw-model synthetic inputs; `pdf_manifest` mới chứa SHA-256
của PDF thật trong pack. `broken_font.pdf` cố ý làm sai ToUnicode mapping của C,
không đổi glyph được vẽ. `scan_no_text.pdf` là ảnh raster của nội dung tự soạn.

Tái tạo bằng `scripts/build_handover_07_fixtures.py` từ `ai_core/`. Script chỉ ghi
vào thư mục fixture này, không gọi model hoặc sửa production config. Font bundled
có thể thay đổi giữa PyMuPDF versions; manifest/test sẽ phát hiện các khác biệt
cần review. Không tự tái sinh fixture khi chạy pytest.
