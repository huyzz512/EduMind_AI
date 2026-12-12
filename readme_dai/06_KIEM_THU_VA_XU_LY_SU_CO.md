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

**Kết quả hiện hành — 12/12/2026, chuẩn bị OpenAI thật:**

| Kiểm tra | Kết quả | Phạm vi / giới hạn |
| --- | --- | --- |
| `pytest ai_core/tests -q` | **411 passed, 0 skipped** | Toàn bộ suite, bật tường minh 2 OpenAI smoke + 1 BGE local smoke theo yêu cầu thử API thật |
| `pytest backend/tests -q` với PostgreSQL binaries | **252 passed, 0 skipped** | Auth/upload/retrieval/learning/quiz/BKT/V2 queue/worker/admin/usage/security, cluster PostgreSQL cô lập |
| `npm test` | **108 passed, 0 skipped** | Contracts, theme/a11y, flashcard, controls, navigation, mindmap mapping |
| `npm run lint:types` | **Pass** | TypeScript toàn frontend |
| `npm run build` | **Pass** | Next 15.5.29 production, 9 trang; proxy API8001 |
| `node --test ai_core/scripts/review_handover_07_ui.mjs` | **3 passed** | Acceptance hai node khác ID cùng nhãn, không còn ca KNOWN GAP mong lỗi cũ |
| Production browser + API fixture | **4/4 tổ hợp pass** | 390/1440px × light/dark, không overflow/runtime exception; palette, keyboard, focus, ambient 26s và các chế độ tắt |
| Live Next3001 → API8001 → PostgreSQL riêng | **5/5 PDF pass** | Cookie HttpOnly, upload/poll/pages/chunks/quality, exact spans, dedupe, ACL, xóa tài liệu thử; scan giữ needs_ocr |
| Live thiếu OpenAI key | **Pass** | Knowledge prepare và generation trả 503, không enqueue paid job; không gọi provider |
| CLI `scripts.check_openai_ready` | **Exit 0 / ready=true** | DB ở0015, key hiện hành, PDF/V2 worker online; QA có kiểm tra riêng |
| `pip check` | **Pass** | Editable packages đã cài lại ở thư mục repo mới |

Provider regression thêm các họ model chuẩn/reasoning/chat/custom, strict output/store=false/usage và routing budgets. `backend/tests/test_openai_readiness.py` kiểm fallback none/fixture, pin thật bắt buộc, V1/V2 dùng cùng preparation và invalidation khi đổi model revision. Test không assert kết quả sinh AI giả thành thật.

Lệnh Core/JS bổ sung từ repo root:

```powershell
.\.venv\Scripts\python.exe -m pytest ai_core/tests -q -p no:cacheprovider
node --test ai_core/scripts/review_handover_07_ui.mjs
Push-Location backend
..\.venv\Scripts\python.exe -m scripts.check_openai_ready
Pop-Location
```

Artifact browser cục bộ: `tmp/palette-ambient-review/report.json` và ảnh; live PDF: `tmp/current-local/huy-live-report.json`. Chúng bị ignore và không bảo đảm tồn tại ở checkout khác. Các vòng trước còn kiểm tra drag/touch/SM-2, Quiz, Mindmap/Concept và composite focus; suite hiện hành giữ các regression tương ứng. Không có benchmark người chấm hoặc đo FPS trên thiết bị thật. Vòng offline trước có 408 pass/3 skip; vòng sau đã opt-in theo yêu cầu người dùng và chạy OpenAI/BGE thật, 411/411 pass. OCR thật vẫn chưa cấu hình; scan giữ needs_ocr. Weights BGE/reranker local hiện đã được pin và chạy thành công.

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

## 4. Kết quả kiểm tra với API thật

Báo cáo có thể chia sẻ: [JSON tổng hợp](../output/reports/EduMind_Live_API_Test_2026-12-12.json), không chứa API key, mật khẩu hoặc cookie. **44 lượt gọi OpenAI thật, 49.438 tokens** gồm pipeline V1/V2, kiểm tra kết nối, chẩn đoán và hai Core smoke; HTTP provider đều 200. Không có bảng giá cấu hình nên không suy ra hóa đơn USD.

| Luồng thật | Kết quả |
| --- | --- |
| PDF cuối 2 trang | 82.546 bytes, tiếng Việt đúng, 2 chunks, không invalid chunk; render cả hai trang được kiểm tra |
| Preparation | Snapshot pin loại bỏ lỗi alias lineage; preparation được lập phiên mới khi bật BGE pin, exact evidence giữ nguyên |
| Retrieval/Reader Q&A | BGE1024 thật, tìm thấy 2 passages; answer/explain/example/socratic đều HTTP200, có chunk/page citations; không consent trả403 |
| QA hybrid V2 | Câu có nguồn accepted1; câu ngoài nguồn abstained, không bịa câu trả lời |
| Flashcard/MCQ V2 | Mỗi loại1 accepted, source links; nộp Quiz ghi BKT, lặp submit trả cùng kết quả |
| Cache | Preparation cached=true; Flashcard cache run có cache_hit=true, provider_runs rỗng, DB không có paid call cho job cache |
| Học liệu V1 | Flashcard accepted DQS0.925 sau bật semantic review; summary/MCQ vẫn needs_review khi grounding/consistency uncertain, payload không public |
| HITL | Proposal idempotent; pending giữ v1.0; stale409, owner khác404, nonadmin403 |
| Cộng đồng | Consent403 nếu chưa xác nhận quyền, snapshot chỉ đọc; vote/study lặp chỉ đếm1; không lộ PDF; bộ thử đã thu hồi |
| Browser thật | 390/1440px: consent guard, Flashcard flip, mở Reader đúng trang2, Focus/Esc, Dashboard; không runtime exception/overflow |

**Lỗi còn cần Huy xử lý, không nới gate hoặc sửa thuật toán Core trong vòng này:** summary V2 hai chương lỗi duplicate_claim_id cả lần đầu và một retry; summary tài liệu một trang đã accepted. Mindmap V2 chặn no_explicit_relations vì preparation chưa có unit relation dù nguồn có câu quan hệ; Mindmap V1 bị reject do cạnh không grounded. UI đã có thông báo tiếng Việt rõ hơn; báo cáo không tính các ca này là pass. Xem prompt tái hiện tại [07](07_BAN_GIAO_HUY.md).

Các test thêm gồm phân loại ValidationError preparation thành lỗi an toàn và không biến success reason code của accepted artifact thành cảnh báo “cần kiểm tra”. Core thuật toán/schema/gate/BKT giữ nguyên. Docker demo 3000/8000 chưa rebuild; kết quả trên áp dụng stack mã nguồn mới 3001/8001.
