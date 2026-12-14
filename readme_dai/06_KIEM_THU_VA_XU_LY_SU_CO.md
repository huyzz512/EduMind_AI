# 06 · Kiểm thử và xử lý sự cố

[Mục lục](README.md) · [Cài đặt/vận hành](02_CAI_DAT_VA_VAN_HANH.md)

## 1. Hồi quy tự động

**Kết quả mới nhất — 14/12/2026:** frontend **121 passed**, TypeScript và production build pass; backend **283 passed** gồm PostgreSQL fixture; Core offline **467 passed, 3 skipped, 3 xfailed**. Ba XFAIL là yêu cầu relation endpoint/evidence/direction chưa được Core triển khai, không tính là nghiệm thu thành công. Các case OpenAI/BGE opt-in trong suite được skip; kiểm thử API thật riêng ở dưới. Không sửa `ai_core/`.

### Bản sửa hiệu suất MCQ trong phạm vi Đại

[Báo cáo](../output/reports/MCQ_Efficiency_Fix_2026-12-14.json) · [Bàn giao Huy](07_BAN_GIAO_HUY.md). Model và ngưỡng Core/BKT giữ nguyên.

| Kiểm tra | Kết quả / giới hạn |
| --- | --- |
| Routing | Test model fast/main/review khác tên xác nhận chọn đúng từng task; đổi reviewer model cho phép review lại pending, cùng identity không review mù |
| Source objective | Chọn một unit/ref gốc đã valid; bỏ heading/unanswered task rõ ràng; ưu tiên unit ít dùng; metadata/scope không chứa đáp án riêng tư |
| Cache | Hai objective trên cùng chunk có cache identity khác; reviewer prompt/model cũng phân biệt |
| Batch | Test async xác nhận dừng sau 3 lần không tăng, accepted trùng không tính mới, tăng thật reset streak, cancel/error không tự retry, nguồn thiếu được skip riêng |
| Toàn suite | Backend **283 pass** gồm PostgreSQL cô lập; frontend **121 pass**, types/build pass; Core **467 pass / 3 skip / 3 xfail** |
| API thật ban đầu | Scoped MCQ vẫn needs_review; scope sau thiếu dữ kiện trả422 trước sinh MCQ. Không nới gate hoặc tạo đáp án giả |
| API thật bản cuối | Pool trước thử là3; một request trả503/provider_incomplete, 4096 output tokens, không sinh thêm artifact và UI dừng ngay. Chưa chứng minh tỷ lệ accepted tăng |
| UI | 12 lượt sạch cache và 12 lượt cache hiện tại trên 390px/1440px × sáng/tối không overflow/runtime exception |

Một cảnh báo React hydration #418 xuất hiện ở smoke ngay sau build; không tái hiện ở 24 lượt kiểm tra lại. Chưa xác định nguyên nhân, không thêm suppress để che lỗi; giữ log ở report để theo dõi. Ảnh/raw cục bộ: `tmp/mcq-efficiency-browser/`. Không gọi so sánh model mới, không thay cấu hình model, không dùng test offline để nhận là paid inference đã pass.

### Bổ sung sửa thẻ / Mindmap / Quiz tự động

[Báo cáo bản sửa](../output/reports/Flashcard_Quiz_UI_Fix_2026-12-14.json). Frontend115pass/types/build; backend277pass gồm PostgreSQL cô lập; không sửaCore.

| Ca bổ sung | Kết quả |
| --- | --- |
| Thẻ lỗi người dùng chụp | Xác nhận dữ liệu cũ thật sự trùng hai mặt; thêm một thẻ chỉ nhắc lại tiêu đề. Đã ẩn2thẻ khỏi bộ học, không tự thay đáp án hay xóa lịch sử |
| Admission/cache | V1 trả422 và không lưu thẻ lặp; V2 từ chối với mã an toàn; cache không trả thẻ cũ lặp. Unit test giữ khác biệt dấu thập phân/toán tử |
| Flashcard mới với API thật | `52f97b6664584688b3facafeac4de595` accepted, câu trả lời khác câu hỏi; query ngắn/top_k1 sau một lần query dài bị context_budget_exceeded |
| Mindmap | Đường Bézier cong trở lại; giới hạn nhánh, phân trang và fitView giữ nguyên |
| Quiz tự động | Ô chủ đề/nội dung vẫn trống; sau consent nút tự động gửi1request lấy đề mục từPDF. Test chủ động dừng batch sau requestđầu;200 nhưng cần review, không tuyên bố đã tạo đủ20câu |
| Giao diện | 12tổ hợp component/viewport/theme trên Cốc Cốc, không overflow/runtimeexception; bản build cuối kiểm thêm hiển thị đúng cả2mặt Flashcard mới |

Ảnh và response chi tiết riêng tư: `tmp/card-quiz-fix/`. Các kết quả PDF ở bảng tiếp theo ghi nhận vòng thử trước bản sửa này; không gộp số accepted/quality để che các ca chưa đạt.

### Kiểm thử thật PDF phép nhân bằng tài khoản Đại

[Báo cáo đã lọc](../output/reports/Multiplication_Live_Test_2026-12-14.json) · [Bàn giao Huy](07_BAN_GIAO_HUY.md). Nguồn `phieu_hoc_phep_nhan_tieu_hoc_3_trang.pdf`, SHA256 `05f3b4f12b0f85c39a0d671fcab67212a1ba2fb48b6af109947546aa02aedd49`, document `0242d91d56e44b5ba68eb6ad1131e75b`. Đăng nhập tài khoản admin đã chỉ định, web3000 → API8000 → PostgreSQL dùng chung; không đổi mật khẩu/key hoặc sửa PDF.

| Ca kiểm thử thật | Kết quả và giới hạn |
| --- | --- |
| Upload/parse/DB/retry | Lần đầu lỗi NUL; đã sửa codec backend lossless và requeue đúng job cũ; cuối cùng processed, 3 trang/9 chunk, SHA tải lại trùng nguồn |
| Quality | Trang3 có 1 ký tự lỗi, cảnh báo rõ; OCR confidence null, không gán confidence100% hoặc sửa source |
| Preparation V2 | 8 valid units/8 evidence, completed; một timeout được retry bởi worker |
| Flashcard1/MCQ1 V2 | Đều accepted1; lật thẻ thật và nộp Quiz UI100%, BKT cập nhật0.735294; nộp lặp không tăng BKT |
| Batch5 Flashcard | Sau làm rõ prompt: completed nhưng **0/5 accepted**; public reasons gồm claim_unsupported/grounding_below_threshold/quality_review_required; không phải 5 thẻ được công bố |
| Batch5 MCQ | **generation_claim_links_invalid**; trước sửa chỉ completed0/5 hoặc worker_internal_error. Đã thêm thông báo đúng và chặn retry lỗi contract |
| Summary/Mindmap V2 | context_budget_exceeded ở full scope; không phải lỗi PDF parse và không nới budget/gate |
| Hỏi đáp V2 | Câu trong nguồn accepted1; câu ngoài nguồn abstain an toàn |
| Reader AI | Answer/explain/example có citation; explain còn rất ngắn. Socratic từ chối vì thiếu evidence, chưa nghiệm thu guidance sư phạm |
| V1 | Summary/Flashcard needs_review, MCQ/Mindmap rejected; không có pool accepted để test tiếp SM-2/HITL/community trên chính file này |
| Cốc Cốc thực tế | 40 lượt xem, 390/1440px × sáng/tối; library/dashboard/Reader/tóm tắt/thẻ/quiz/mindmap/quality/V2 và Mindmap123trang; không overflow/runtime exception |
| Tương tác bổ sung | Focus ẩn header, Pomodoro25:00, Esc thoát; chọn văn bản mở toolbar, lưu thẻ cá nhân ở cả2viewport; tìm nguồn không gọi LLM, mở Split-View/highlight đúng và Esc đóng |
| Vừa khung Mindmap sau build cuối | 8/8 ca trên2PDF ×390/1440px ×đóng/mở; mọi node nằm trong khung; sửa minZoom cũ làm cắt nhánh mobile |
| Smoke sau restart | Web, proxyAPI, DB health và unauthenticated guard **4/4** |

Ảnh/report chi tiết cục bộ: `tmp/multiplication-browser/`, `tmp/multiplication-live/`; không chia sẻ raw response/đáp án/key. Render nguồn đã đối chiếu 3 trang. Reader text là văn bản trích xuất, không đảm bảo giữ bảng/cột như PDF gốc; bài nối cột cần xem PDF. Chưa đo FPS thiết bị thật hoặc có human gold đánh giá sư phạm.

**Kết luận:** web/nguồn/nhánh Mindmap đã vá và regression pass; **chưa nghiệm thu toàn bộ AI production** do batch generation, full-scope budget và các phần Huy còn mở. Kết quả bên dưới là lịch sử ngày12/12, không gộp thành kết quả hiện tại.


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

**Mốc kiểm thử trước vòng đánh giá web — 12/12/2026:**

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

## 5. Đồng bộ cấu hình/cổng và dropdown header (12/12/2026)

Đây là cấu hình vận hành hiện tại, thay phiên3001/8001 trong báo cáo API lịch sử ở trên. Web3000 → API8000 → edumind_db, kho backend/uploads. Frontend lint:types và **108 test pass**, production build pass; Backend **253 test pass**, gồm PostgreSQL test fixture cô lập và kiểm tra upload path không đổi theo cwd; **4 deployment contract tests pass**. Hai cấu hình Compose đều qua config --quiet.

Dữ liệu ba nguồn đã được sao lưu và nhập transaction:10 tài khoản,14 tài liệu;14/14 PDF khớp SHA256, mật khẩu tài khoản Docker được giữ. Startup/smoke chỉ dùng web3000;3001/8001 đã ngừng nghe. Không sửa ai_core, không đổi logic sinh học liệu/Quality Gate/BKT. Không phát sinh lượt gọi OpenAI để kiểm tra UI/cấu hình.

Artifacts kiểm tra browser/schema ở tmp/unified-browser-review và tmp/unify-3000-backup bị ignore; hướng dẫn restart hiện hành ở [02](02_CAI_DAT_VA_VAN_HANH.md).

Browser production với dữ liệu đã hợp nhất:390/1440px × sáng/tối pass; dropdown trống hiển thị recent từ API (tối đa6), lọc/case-insensitive, empty state, Esc/click ngoài và điều hướng; card surface85%/blur12px, ambient blur75px/26s; Reader trang2, Focus/Esc và pulse opacity-only trong reduced-motion. Không overflow/runtime exception. Restart launcher đã thử thành công, cả4 smoke qua proxy3000 pass; provider_calls không tăng (0 lượt gọi AI mới).

Danh sách file thay đổi của vòng này:

| Nhóm | File |
| --- | --- |
| UI | `frontend/app/globals.css`, `frontend/components/site-shell.tsx` |
| Frontend config | `frontend/.env.local` (private), `frontend/.env.local.example` |
| Frontend tests | `frontend/tests/compact-product.test.mjs`, `frontend/tests/data-centric.test.mjs` |
| Backend config | `backend/.env` (private), `backend/.env.example`, `backend/app/core/config.py` |
| Backend tests | `backend/tests/test_config.py`, `backend/tests/test_openai_readiness.py` |
| Docker | `infra/docker/compose.full.yml`, `infra/docker/compose.db.yml`, `.env.docker.example` |
| Khởi chạy/smoke | `tools/run_local.py` (mới), `tools/smoke_docker.py`, `tools/test_step12.py` |
| Tài liệu | `readme_dai/02_CAI_DAT_VA_VAN_HANH.md`, `readme_dai/04_FRONTEND_VA_TRAI_NGHIEM.md`, file06 này |

`document-quiz.tsx` đã có Celebration với ngưỡng>=80% và eventId theo session, nên không thêm instance trùng. `frontend/next.config.ts` đã có proxy8000 đúng, giữ nguyên logic. Các launcher tạm dùng3001/8001 được vô hiệu hóa; script live smoke cục bộ chuyển về3000. Không sửa ai_core.

## 6. Đối chiếu đánh giá web, tài khoản Đại và kết quả thật

Báo cáo gọn: [EduMind_Web_Review_2026-12-12.json](../output/reports/EduMind_Web_Review_2026-12-12.json). Ảnh và nhật ký cục bộ: `tmp/review-browser/`, `tmp/review-interactions/`, `tmp/review-navigation/`, `tmp/review-audit/`. Không commit private credential, raw responses hoặc thư mục tmp. Không thay file nào trong `ai_core/` ở vòng này.

| Kiểm tra hiện tại | Kết quả / giới hạn |
| --- | --- |
| Frontend | 110 tests pass; `lint:types` và `build` pass, Next production qua proxy8000 |
| Backend | 256 tests pass; auth/password/session, API/worker/PG, HITL, source scope, overview read-only; test DB cô lập |
| Core | 408 passed, 3 opt-in skipped; không gọi thêm real Core tests trong lần hồi quy này |
| Cốc Cốc | 44 lượt: 11 trang × 390/1440 × sáng/tối; không overflow/runtime exception hoặc lỗi API ngoài thông báo Mindmap đã biết |
| Tương tác thực tế | Focus/Esc; 4 thao tác toolbar khi chọn text; xác nhận mật khẩu không khớp; topic Summary/Quiz cùng 4 đề mục từ PDF; chọn topic điền form |
| Dẫn chứng | Retrieval trong Reader tìm nguồn, mở Split-View đúng chunk có highlight tím, Esc đóng; không sửa text nguồn để khớp trích dẫn |
| Admin HITL | Admin độc lập duyệt góp ý smoke có sẵn lên v1.1; AI payload trước/sau giống nhau; không nâng DQS/BKT |
| Vận hành | Health/proxy/DB/auth smoke4/4, hai Compose config valid; local4 services chạy trên3000/8000 và một PostgreSQL Docker |
| Secrets | Tài khoản Đại admin, mật khẩu mới riêng tư; thu hồi phiên cũ. PostgreSQL đã rotate theo xác nhận, API key/JWT giữ nguyên |

**PDF thật của Đại:** document `6785a3984676486f817630f555f3a074`, hai trang, hai chunks. Preparation8.16s; Flashcard accepted1/10.28s; MCQ accepted1/8.12s, chấm100% và repeat idempotent; Summary accepted1/12.17s; Mindmap failed `no_explicit_relations`/2.11s. Lỗi duplicate_claim_id của lần trước vẫn cần fixture/patch của Huy: một lần thành công hiện tại không chứng minh lỗi đã hết.

Retrieval trước index trả không có nguồn và từ chối trả lời an toàn; đây là thiếu bước chuẩn bị trong harness, không được tính là retrieval pass. Sau khi gọi endpoint index như frontend, BGE real_model có2 passages, answer104 ký tự/2 citations,3.08s. V1 Flashcard/MCQ lần này đều needs_review, DQS null, không công khai payload do thiếu consistency/grounding dù semantic review completed. Không ép accepted để có nội dung cho deck/tab Quiz V1; học liệu V2 accepted xem trong AI Pipeline v2.

Đợt thử trên tài khoản Đại ghi nhận thêm **16 generation calls** và6 sự kiện count-token,12.082 input/2.461 output tokens. Chi phí tăng ước tính theo token khoảng **$0.00328890**, không phải hóa đơn. Admin toàn bộ lịch sử có57 generation calls được định giá,0 lượt thiếu giá, tổngước tính$0.01396140 sau khi thêm giá cho cả alias/snapshot; không nhầm số lịch sử này với chi phí riêng đợt thử. Giá tham chiếu ở [OpenAI GPT-4o mini](https://developers.openai.com/api/docs/models/gpt-4o-mini).

**Các lỗi giao diện đã quan sát và sửa:** graph mobile bị scale quá nhỏ → zoom khởi đầu ít nhất0.65 và danh sách nguồn mở sẵn; các nút header mobile có hàng trống/icon trùng → sắp lại grid và icon share/focus riêng; Reader note chèn trong flex row làm ép PDF → chuyển note ra trên khung; card blur đại trà → surface90% không blur; font-size0 mobile → icon và sr-only. Ảnh kiểm tra lại cho chữ có khoảng cách rõ; graph lớn dùng pan/zoom và danh sách, không ép tất cả nhãn thành vài pixel. Cảnh báo API thoáng qua trong lúc thử song song không còn tái hiện sau restart; vòng cuối chờ metadata load xong và từ chối pass khi còn lỗi API.

**Report160.8MiB:** đã rút `EduMind_Live_API_Test_2026-12-12.json` từ168.563.196 xuống19.798 bytes bằng `tools/compact_ai_report.py`; giữ counts/status/IDs, loại raw payload, giới hạn độ sâu/list/chuỗi. Bản gốc giữ tại `tmp/review-audit/original-live-api-report.json`, không mất dữ liệu. Report cũ vẫn phản ánh cổng và kết quả lịch sử, không đổi lịch sử thành kết quả hiện tại.

**Còn mở:** lỗi Core/research ở [07](07_BAN_GIAO_HUY.md); PDF.js/SSE/cloud SM-2 & notes là backlog Product ở [04](04_FRONTEND_VA_TRAI_NGHIEM.md). Tài liệu2 trang không chứng minh hiệu năng nhiều chương/OCR/human benchmark. Prompt tạo corpus mới: [08](08_PROMPT_PDF_KIEM_THU.md). Không hứa PDF mới sẽ tự khắc phục lỗi extractor hay bảo đảm vượt gate.

File sửa trong vòng đánh giá web:

| Nhóm | File chính |
| --- | --- |
| Backend overview/topic | `app/services/{document_topics,mindmap_overview}.py`, `app/api/v1/endpoints/{learning,admin}.py`, `tests/test_document_overview.py` |
| Mindmap/UI | `components/{document-mindmap-overview,learning-mindmap,document-detail,document-learning,document-quiz,document-reader,site-shell,community-publish,ui-icon}.tsx`, `app/{globals.css,page.tsx}` |
| Account/Admin | `app/{account,login,admin}/page.tsx`, `components/admin-content-reviews.tsx`, `lib/{api,types,graph-layout,topic-suggestions}.ts` |
| Frontend dependency/tests | `package.json`, lockfile; `tests/{graph-layout,flashcard-deck,home-tabs}.test.mjs` |
| Vận hành/report | Private `backend/.env`, `.env.docker`; `tools/compact_ai_report.py`; báo cáo output và nhật ký tmp |
| Tài liệu | `readme_dai/{README,02,03,04,06,07,08}*.md` |

Các cấu hình cổng/proxy/launcher đã sửa ở vòng trước vẫn giữ; không hoàn nguyên thay đổi có sẵn hoặc bản PDF trong working tree người dùng đã xóa.
