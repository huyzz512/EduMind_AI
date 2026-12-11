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

**Mốc hồi quy đã ghi nhận trước đợt gom tài liệu (11/12/2026):** frontend 103 pass, backend 232 pass không skip, TypeScript/build pass; production UI với API fixture có 12 nhóm kiểm tra ở 390px/1440px, không runtime exception. Đây là kết quả của vòng triển khai trước, không phải tuyên bố chạy lại full suite cho lần sửa tài liệu này. Ảnh/JSON ở `tmp/advanced-ui-review/` là artifact cục bộ, không bảo đảm tồn tại trong checkout khác.

**Vòng Compact Workspace / Motion:** frontend **105/105 pass**, TypeScript và build pass. Thêm kiểm tra tỷ lệ cache khi số liệu thiếu/rỗng, không biến provider cached tokens thành token tiết kiệm và giữ các control Reader/gesture. Production browser với API fixture/PDF hợp lệ qua 6 nhóm kiểm tra ở 390px/1440px, không runtime exception; header danh nghĩa 56px, toolbar Reader 42px (đo 43px gồm border), vùng đọc desktop 768px tại viewport cao 1000px. Artifact cục bộ: `tmp/compact-motion-review/`. Không sửa backend/AI Core, không gọi model thật và chưa benchmark FPS trên thiết bị thực.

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
