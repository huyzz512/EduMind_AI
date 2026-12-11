# 06 · Kiểm thử và xử lý sự cố

[Mục lục](README.md) · [Cài đặt/vận hành](02_CAI_DAT_VA_VAN_HANH.md)

## 1. Hồi quy tự động

Từ repo root, dùng môi trường đã cài dependency:

```powershell
Push-Location frontend
npm.cmd test
npm.cmd run lint:types
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider
```

Test PostgreSQL cần opt-in binaries. Fixture tạo cluster/cổng riêng, không kết nối `DATABASE_URL` đang chạy:

```powershell
$env:EDUMIND_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider
Remove-Item Env:EDUMIND_TEST_POSTGRES_BIN
```

Sửa đường dẫn theo máy. Không có biến này thì các test PostgreSQL skip; không ghi nhận đó là kiểm thử concurrency đầy đủ. Các test model thật/AI Core là quy trình riêng của Huy, không tự bật bằng key sản phẩm.

**Mốc hồi quy hiện hành (12/12/2026, vòng tiếp nhận bàn giao Huy 07):**

- `npm test`: **107/107 pass**; `npm run lint:types` và `npm run build` pass.
- `pytest backend/tests`: **241/241 pass, không skip**, gồm PostgreSQL cô lập. Các test mới tại `test_product_core_adapters.py` kiểm tra scope/revision/fingerprint của góp ý, không suy diễn nhãn người chấm, chuẩn hóa concept và V1/V2 hội tụ trên cùng mastery row.
- Kiểm tra production browser với API fixture/PDF hợp lệ: 7 nhóm ở 390px/1440px, không runtime exception. Gồm header đo đủ 52px, thư viện gọn/tìm kiếm mobile, drawer quote/chunk và Esc trả focus, kéo chuột/vuốt cảm ứng lưu recall/SM-2, không click lật nhầm, đáp án Quiz giữ qua chuyển câu, reduced motion/data saver.
- `npm audit`: **0 vulnerabilities** sau vá Next 15 cùng major và override PostCSS 8.x; không dùng nâng major cưỡng bức.
- Unit nguồn kiểm tra Python/UTF-16, chunk overlap/unknown/sai text/sai trang, bảo toàn khoảng trắng giữa các segment; selector không nội suy ID vào CSS.

- AI Core offline: **395 passed, 3 deselected** bằng `pytest ai_core/tests -m 'not real_api and not real_model'`. Đây là chạy tương thích runtime hiện hành, không sửa Core và không gọi model.
- `backend/tests/test_huy_pdf_handover.py`: 5 regression lấy PDF/hash/expected trực tiếp từ manifest Huy, chạy API/worker thật trên DB test; kiểm private source, dedupe, exact spans và confidence null. Frontend đọc concept fixture Huy để giữ hai node cùng nhãn, mastery/cạnh/link luyện riêng và cycle không lặp vô hạn.
- Live local stack Next 3001 → API 8001 → PostgreSQL riêng: 5/5 PDF synthetic qua session cookie HttpOnly, upload/poll/pages/chunks/quality, đối chiếu exact spans, dedupe và xóa bản thử. Scan giữ `needs_ocr`, không sinh chunk giả; quality chưa chạy giữ pending. Report cục bộ `tmp/current-local/huy-live-report.json`.
- Browser mới tại 390px/1440px: hai node Java khác ID cùng hiện, BKT 45%/90% và link luyện riêng, giữ cạnh, không overflow/runtime exception. Artifact `tmp/huy-mindmap-review/` (API fixture, không phải model thật).
- Probe `ai_core/scripts/review_handover_07_ui.mjs` hiện **2 pass, 1 fail có giải thích**: ca `KNOWN GAP` cố ý yêu cầu giữ lỗi cũ `nodes.length=1`; sau sửa đúng là 2. Không sửa file của Huy trong `ai_core/`; đã chuyển acceptance mong muốn sang frontend test và ghi đề nghị Huy cập nhật characterization. Không tính probe cũ này là đã pass.

Artifact trình duyệt ở `tmp/library-ui-review/` là dữ liệu kiểm thử cục bộ, không bảo đảm tồn tại ở checkout khác. Không sửa `ai_core/`, không gọi model thật; kết quả này không thay thế benchmark AI hay đo FPS trên thiết bị thật.


**Vòng đồng bộ phần thân/focus/nhãn AI Pipeline v2 (12/12/2026):** frontend **107/107 pass**, `lint:types` và production `build` pass. Test hiện có giữ nguyên. Đối chiếu AST xác nhận **105 lời gọi api/fetch trong 55 TSX không đổi**; không sửa backend hoặc AI Core trong vòng UI này.

Browser với API fixture đã kiểm tra 390px/1440px × light/dark: panel padding 14/16px, bo 12px, select 40px, header 52px; Learning Card bo 16px/body p14/16px. Các ô email, mật khẩu, tìm thư viện/header/mobile, chủ đề/câu hỏi học liệu, tìm Reader, chat, palette có đúng một focus ring; composite không còn viền/shadow của input. Kiểm tra tra cứu vẫn gửi query đúng API, tab `ai-v2` dùng nhãn mới, trang Summary/Quality/V2/Dashboard không overflow, không runtime exception. Forced-colors giữ focus viền phía trong. Artifact cục bộ: `tmp/ui-density-review/report.json` và ảnh; audit đầy đủ các ô nhập tại `tmp/ui-self-audit.json`. Đây là kiểm tra UI với fixture, không phải phép đo model.


**Vòng Quick Search/hover/ambient (12/12/2026):** `npm test` **107/107 pass**, `lint:types` và `build` pass; điều chỉnh test submit header theo nhãn phím tắt mới, giữ kiểm tra submit thư viện/mobile. Đối chiếu AST: 105 lời gọi API/fetch trong 55 TSX giữ nguyên; không sửa AI Core/backend.

Browser production với API fixture ở 390px/1440px × sáng/tối: palette width 366/540px, top 88px tại viewport được thử, autofocus/focus trap, ESC button/keyboard và trả focus; Ctrl/Cmd K, Enter tra cứu đúng API, phím mũi tên Reader và Esc đóng palette trước khi thoát Focus. Header không trùng icon desktop; submit thư viện/input đều 40px. Hover không còn pseudo radial, có viền/shadow/nâng 2px. Ambient không bắt chuột, 24s, ẩn đúng trong Focus/reduced motion/low bandwidth/high contrast. Không overflow/runtime exception. Artifact cục bộ: `tmp/palette-ambient-review/`.

## 2. Tiêu chí nghiệm thu thủ công

| Luồng | Kết quả cần thấy |
| --- | --- |
| Auth | F5 giữ phiên; đổi mật khẩu/logout-all thu hồi token cũ; người khác không mở PDF riêng |
| PDF/worker | Job có trạng thái thật; tab ẩn/quay lại không polling chồng; retry không sinh job trùng |
| Quality | 5 mốc dùng dữ liệu thực; confidence thiếu không thành 0 hoặc 100%; heatmap nhảy đúng trang |
| Source | Quote/offset khớp raw text, kể cả quote lặp/emoji; unknown không bị đoán; Esc/focus đúng |
| Quiz | Không key trước nộp; nộp lặp cùng đáp án không tăng BKT hai lần; điểm/giải thích đúng server |
| Flashcard | Chuột/touch/phím hoạt động; không còn DOM thẻ cũ; SM-2 1→6→nhân ease, sai reset; Enter sau vuốt vẫn lật |
| Mindmap | Đúng concept ID/BKT; chỉ cạnh có evidence; drag, search, pan/zoom và lọc bài hoạt động |
| Review | Pending giữ version; chỉ admin khác người gửi xác minh nguồn hiện tại; stale bị chặn |
| Cộng đồng | Consent công bố, chỉ đọc, không lộ PDF/key; vote/study không đếm trùng; thu hồi/stale bị ẩn |
| Trợ năng/motion | 390px/1440px, light/dark, reduced motion/data saver, focus ring, keyboard và screen reader labels |

## 3. Health và chẩn đoán

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/db
```

`/health` chỉ kiểm tra API; `/health/db` chạy SELECT 1. Hai endpoint này không chứng minh worker/model sẵn sàng. Kiểm tra worker heartbeat/status và feature flags riêng. Log API có request ID, mã lỗi và latency; đối chiếu cùng ID giữa UI/API. Không đưa PDF, key hoặc raw provider body vào ticket/log công khai.

| Triệu chứng | Kiểm tra / xử lý |
| --- | --- |
| 401, F5 mất phiên | Cookie, hostname/origin, thời hạn, token version; đăng nhập lại sau thu hồi |
| 404 nguồn/tài liệu | ID và quyền owner; không mở quyền public để chữa lỗi |
| 409 knowledge/gate | Mã lỗi và diagnostics valid/needs_review/invalid; chọn topic có nguồn hoặc sửa pipeline nguồn, không bypass gate |
| Chọn nhiều câu nhưng pool ít | Mỗi request hiện có thể sinh một câu; vòng fill có giới hạn/consent. Dừng nếu không có tăng trưởng; không nhân bản câu để đủ số |
| 422 | So payload với Swagger/schema và phiên bản API; không bỏ validation |
| 429 | Phân biệt rate limit, quota và Redis auth lỗi; đọc Retry-After/config thay vì retry dồn |
| 503 / model không sẵn sàng | Mode, weights/revision/path, key/model được phép, worker online; không giả kết quả fixture thành model thật |
| Timeout / ECONNRESET | Proxy rewrite và transport, log frontend/backend, trạng thái job trước khi gửi lại. GET/body thường 30s; POST 180s theo transport; proxy local 180s không bỏ giới hạn của host khác |
| Worker kẹt queued | DB URL dùng chung API/worker/migrate, queue flags, heartbeat/lease, worker process/profile, Redis wakeup/polling |
| Theme/selection lệch | Reduced motion/data saver, browser View Transitions support; menu/canvas phải ở body portal, không bị transform route đổi containing block |
| PDF khó đọc | So raw/clean/display; lỗi font/OCR cần xử lý nguồn. Không sửa hash/offset để che lỗi |
| Xóa file còn quarantine | Log `document_quarantine_cleanup_pending`; đối chiếu DB/file trước phục hồi hoặc dọn, không xóa thư mục hàng loạt |

Nếu model cần dữ liệu/contract mới, dùng [bàn giao Huy](07_BAN_GIAO_HUY.md). Nếu container chạy code cũ, cập nhật theo **02**, không chép ZIP hotfix và không xóa volume để thử lại.
