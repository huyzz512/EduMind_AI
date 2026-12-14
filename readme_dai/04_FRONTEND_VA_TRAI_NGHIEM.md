# 04 · Frontend và trải nghiệm học tập

[Mục lục](README.md) · [Nghiệm thu](06_KIEM_THU_VA_XU_LY_SU_CO.md)

## 1. Bản đồ tính năng

| Không gian | Hành vi | File chính trong `frontend/` |
| --- | --- | --- |
| Shell | Điều hướng, theme, trợ năng, Focus, palette | `components/site-shell.tsx`, `study-provider.tsx`, `command-palette.tsx` |
| Thư viện | Tìm/lọc/phân trang PDF riêng; tab cộng đồng | `app/documents/page.tsx`, `components/community-library.tsx` |
| Reader | PDF/text, tìm trang, source drawer, chọn văn bản và hỏi đáp | `components/document-reader.tsx`, `evidence-drawer.tsx`, `lib/reader-navigation.ts` |
| Quiz | Chọn pool accepted, làm từng câu/toàn bộ, khôi phục bài, server grading, mastery | `components/document-quiz.tsx`, `lib/quiz-display.ts` |
| Flashcard | Hai mặt 3D, vuốt/phím, lọc, lịch SM-2 | `components/document-flashcard-deck.tsx`, `lib/learning-local.ts` |
| Mindmap | Node BKT, search, kéo/pan/zoom/minimap, nhánh và luyện theo concept | `components/learning-mindmap.tsx`, `lib/mindmap-display.ts` |
| Chất lượng/V2 | 5 mốc, cảnh báo, heatmap, trạng thái worker/gate và retry | `components/pipeline-stepper.tsx`, `document-quality.tsx`, `document-v2-lab.tsx` |
| Dashboard | Bento, score trend, ưu tiên ôn, streak/XP, lịch nhiệt và huy hiệu | `app/dashboard/page.tsx`, `components/activity-bento.tsx`, `priority-review.tsx` |

## 2. Nguồn và tương tác AI

Quiz sau chấm và mặt sau thẻ có huy hiệu `[Trang X • Đoạn #Y]` khi metadata đủ. Bấm nguồn mở Split-View, cuộn tới trang/đoạn và pulse viền tím 300ms × 4. Esc đóng dialog, trả focus.

Backend đối chiếu quote và `source_spans` với raw page; frontend đổi Python offsets sang UTF-16, kể cả Unicode/emoji. Không có exact span thì chỉ highlight quote duy nhất; không chọn bừa trong các đoạn lặp. Bản display loại glyph lỗi không được thay thế nguồn chuẩn để xác minh.

Chọn **Đọc văn bản**, bôi đen >15 ký tự để mở menu giải thích, ví dụ, Socratic hoặc tạo thẻ tự viết. Menu nằm phía trên vùng chọn nếu đủ chỗ; cạnh viewport có fallback. Menu và canvas dùng portal vào body để không lệch theo transform của chuyển cảnh.

Hỏi AI cần đồng ý gửi nguồn ra ngoài; tạo thẻ tự viết lưu cục bộ, chưa được AI kiểm định. Skeleton và chữ hiện tăng dần là presentation của response đã nhận, **chưa phải API streaming**. Ứng dụng không đọc được selection bên trong PDF viewer native; dùng bản text cho menu này.

## 3. Cá nhân hóa và dữ liệu học

- Mindmap nối bằng concept ID chính xác. `prepareMindmap` chỉ bỏ node ID trùng, giữ các node khác ID dù cùng nhãn (ví dụ Java/ngôn ngữ và Java/đảo); giữ cạnh và mastery riêng. Làm sạch nhãn một lần; duyệt nhánh dùng hàng đợi có con trỏ, không `shift()` hoặc chép lại mảng children qua từng cạnh. Màu UI: <50% đỏ, 50–79% vàng, ≥80% xanh ngọc; không đổi category/threshold Core. Thiếu quan sát hiện chưa có BKT, không gán 0 giả.
- Quiz chỉ highlight đúng/sai sau server chấm. Gợi ý Socratic hiện là khung tự suy luận từ đề bài công khai; phân tích sau chấm dùng lựa chọn/đáp án/explanation của server, chưa có rationale AI riêng cho mỗi distractor.
- SM-2 quy đổi đã nhớ thành grade 4, chưa nhớ thành grade 2. Đúng liên tiếp: 1 ngày → 6 ngày → interval × ease; sai reset repetitions, interval 1 ngày; ease tối thiểu 1,3. `nextReviewAt/easeFactor/interval/repetitions` lưu theo user/document trên thiết bị.
- Tab cần ôn hôm nay gồm thẻ chưa học/đến hạn trong ngày. Dashboard kết hợp dấu cần ôn, lịch SM-2 và BKT có câu hỏi phù hợp. Local recall không được gửi như quan sát BKT.
- Dashboard tính streak, XP và 84 ngày theo múi giờ Việt Nam từ lịch sử server; không bịa sự kiện khi chỉ mở trang. XP = 10/câu đúng + 5/Quiz nộp + 5/góp ý đã xác minh. Đây chưa phải sổ thưởng vĩnh viễn độc lập với việc xóa dữ liệu nguồn.
- Huy hiệu có tiêu chí: người thực sự duyệt góp ý của người khác, chuỗi 7 ngày, Quiz từ 80%. Gửi báo sai không tự nhận huy hiệu kiểm chứng.

## 4. Phím tắt, motion và trợ năng

| Thao tác | Phím |
| --- | --- |
| Mở palette | Ctrl/Cmd K; hoặc icon/ô tìm trên header |
| Lật thẻ | Space; Enter khi focus nút thẻ |
| Đánh giá thẻ | ← chưa nhớ, → đã nhớ; nút trước/sau vẫn chỉ chuyển thẻ |
| Chọn đáp án trong Focus Quiz | 1–4 |
| Chuyển câu/trang trong Focus | ←/→ theo không gian đang học |
| Đóng dialog / thoát Focus | Esc; dialog được đóng trước |

Focus ẩn điều hướng ngoài, mở rộng vùng học; Pomodoro 25:00 có chạy/dừng/đặt lại, tính bằng deadline để đúng khi tab nền.
Palette có phạm vi lệnh/tài liệu/hỏi tài liệu hiện tại; mở luồng tạo Quiz không đồng nghĩa tự xác nhận một lượt gọi AI trả phí.

Motion dùng CSS/transitions kết hợp Framer Motion, chủ yếu 150–300ms, curve `cubic-bezier(0.22, 1, 0.36, 1)`; pulse nguồn tổng 1,2 giây. Theme hỗ trợ View Transitions lan từ nút và fallback; confetti canvas ngắn khi Quiz ≥80% hoặc đạt mốc streak mới. Tôn trọng reduced motion.

Menu trợ năng lưu tùy chọn dyslexia-friendly (font rõ, giãn chữ, dòng 1,85), tương phản cao, tiết kiệm dữ liệu. Data saver tắt motion, ưu tiên text và giảm batch/retrieval/cộng đồng theo cấu hình UI. Ghi chú, marks, SM-2 chưa đồng bộ nhiều máy; storage bị chặn phải báo/cho tiếp tục phiên phù hợp.

## 5. Compact Workspace và motion nâng cao

- Header chính **52px** (gồm border); desktop dùng ô tìm nhanh với nhãn Ctrl K, icon palette chỉ hiện trên mobile; thư viện và menu mobile có nút submit thực; thanh tài liệu gộp tên/metadata/trạng thái/làm mới, nối trực tiếp dải tab. Desktop có sticky header; mobile bố trí gọn theo chiều rộng và giữ tab cuộn ngang.
- Reader bỏ tiêu đề lặp, gộp trang/zoom/tìm kiếm/trợ lý vào toolbar khoảng 42px trên desktop. Mobile giữ vùng chạm lớn và cuộn ngang toolbar; vùng PDF/text không bị thu nhỏ theo toàn bộ số nút.
- Hero có aurora/dot grid; Live Preview cho thử 3 chế độ với **dữ liệu minh họa**, không gọi generation hay tạo điểm BKT giả cho người dùng.
- Upload hỗ trợ kéo thả một PDF, dùng chung validation với chọn tệp. Glow khi drag, laser scan chỉ ở trạng thái upload/xử lý thực; stepper giữ 5 mốc, bổ sung beam SVG và particles theo hướng responsive.
- Deck giữ 2 lớp thẻ trang trí và lật 3D; `SwipeCard` dùng Framer `drag="x"`, MotionValue cho độ xoay/stamp ĐÃ NHỚ–CẦN ÔN và lực trả thẻ. Không cập nhật React state theo từng pointer move; bỏ handlers kéo/tilt thủ công. Vuốt bị hủy không ghi lịch ôn; không lật nhầm do click tổng hợp sau drag.
- Mindmap chỉ chạy stroke-dashoffset trên cạnh của nhánh hover/chọn; vẫn giữ evidence và smooth pan/zoom. Pill điều hướng dùng anchor/ARIA hiện hữu; hover thẻ dùng viền sắc và nâng nhẹ 2px; đã bỏ radial spotlight và pointer tracking không còn dùng.
- `canvas-confetti` quản lý canvas riêng qua portal; cleanup dùng `reset()`, không tự viết vòng vật lý. Chạy khi Quiz ≥80% hoặc mốc streak, tắt khi reduced motion/data saver. Icon dùng import tĩnh từ `lucide-react`, giữ API `UiIcon`.
- Admin hiển thị tỷ lệ **sự kiện cache / (cache + generation calls gồm retry)**; đây không phải tỷ lệ logical request. Provider cached input token là chỉ số riêng. API hiện chưa có token tiết kiệm đối chứng hoặc cache metrics theo job/tài liệu: badge V2 ghi chưa có số liệu/chưa đo, không suy ra từ budget hay cache hits.

## 6. Thành phần motion và định vị nguồn

- `MotionNav` dùng `LayoutGroup` riêng mỗi nav và `layoutId="active-nav-pill"` / `"doc-tab-pill"`; pill nằm trong link `aria-current`, không còn observer đo kích thước. Quiz dùng `AnimatePresence` và `QuestionFrame`; state đáp án nằm ngoài phần chuyển cảnh, fieldset đang thoát có `inert`.
- `StudyDialog` giữ native dialog/focus trap/top layer, dùng Framer cho mở/đóng 250ms; evidence drawer dùng cùng primitive. `useLibraryMotion` gộp reduced motion với tùy chọn tiết kiệm dữ liệu.
- Reader/drawer nhận chunks qua API có AbortSignal/deadline hiện hành. `readerPageBlocks` chỉ gắn `data-chunk-id` với exact spans đã kiểm tra raw/chunk substring; overlap không nhân đôi nội dung. Vị trí nguồn dùng raw offset, còn display có thể gộp dòng; giữ khoảng trắng giữa các segment. Chunk thiếu mapping hiển thị giới hạn, không tự gắn ID lên toàn trang.
- Thư viện bỏ banner lớn, thu nhỏ stats; tìm kiếm và hai bộ lọc gọn trên mobile. Thanh tài liệu giữ tên/trạng thái/làm mới cùng hàng, tab ngay dưới; các thao tác phụ xuống hàng khi cần.
- Next 15 dùng PostCSS 8.x đã vá qua `overrides.next.postcss`; khi đổi Next phải kiểm tra lại override, build và `npm audit`, không dùng `audit fix --force` để nhảy major vô tình.

## 7. Thang kích thước và focus thống nhất (12/12/2026)

Rà soát 55 TSX trong app/components và globals.css, gồm 25 ô nhập văn bản/textarea. Các thẻ Learning, Dashboard/Bento, Quality, AI Pipeline v2, thư viện, Quiz, nguồn tài liệu và Admin đã dùng cùng thang khoảng cách; không đổi API/handlers hoặc slug `ai-v2`.

| Thành phần | Kích thước chuẩn |
| --- | --- |
| `.panel` | Bo 12px; padding 14px, từ sm là 16px |
| `.glass-panel` | Bo 12px; padding 16px, từ sm là 20px |
| `.input-field`, `.edm-select-trigger` | min-height 40px, bo 12px, px 12px/py 8px, text-sm |
| `.btn-primary/.btn-secondary/.btn-quiet` | min-height 40px, px 14px/py 8px, bo 12px |
| `.soft-note` | p 12px, text-xs → sm:text-sm, line-height 24px |
| Learning Card | Bo 16px; body p 14px → sm:16px; khoảng cách nội dung 14px |
| Lưới Dashboard/Bento | gap 12px, các khối chính cách 16px |

Text input/textarea độc lập dùng border-primary + box-shadow 3px/16%, không dùng outline-offset dương. Composite dùng `.edm-field-shell`, `.edm-search-shell` hoặc `.edm-reader-search`: container overflow-hidden/min-w-0 nhận focus-within; input/textarea bên trong có flex-1/min-w-0, không border/outline/shadow riêng. Áp dụng cho tìm thư viện/header/mobile, Command Palette, chat Reader, tìm từ khóa, Retrieval và mật khẩu có nút hiện/ẩn. Checkbox/radio/nút/link giữ chỉ báo focus bàn phím; forced colors có fallback outline phía trong khung.

Tab hiển thị **AI Pipeline v2**, mô tả **Xử lý tri thức nâng cao và học liệu kiểm định Quality Gate**. Header, nhãn luyện tập, trạng thái sẵn sàng và thông báo lỗi V2 thống nhất nhãn mới. Flags/endpoint/mode trả từ API giữ nguyên; cảnh báo dữ liệu fixture_test vẫn là cảnh báo dữ liệu mẫu, không đổi thành AI thật.

## 8. Quick Search, hover và ambient (12/12/2026)

- `StudyDialog variant="palette"` có width `min(540px, 100vw - 24px)`, margin-top `min(11vh, 88px)`, bo 16px, backdrop 25% và blur 2px. Title vẫn có tên truy cập sr-only. Ô nhập/icon/ESC nằm đầu, segmented pills ngay dưới; kết quả là hàng gọn, có giới hạn chiều cao và cuộn riêng. Dialog dẫn chứng/góp ý dùng biến thể mặc định.
- Nút ESC trong palette dùng cùng cơ chế đóng của native dialog, chờ motion kết thúc rồi trả focus. Ctrl/Cmd K, Esc và phím mũi tên hiện hành giữ nguyên; QA hỗ trợ Enter hoặc nút Tra cứu gắn với form. Consent, AbortController, deadline và các lời gọi API không đổi.
- Header desktop dùng dropdown `edm-search-results` ngay dưới ô nhập; focus/click khi trống hiện tối đa6 tài liệu gần nhất, gõ để lọc trực tiếp, Esc hoặc click ngoài đóng. Không click mở modal và không hiển thị nhãn Ctrl K. Mobile/Focus giữ nút Tìm nhanh không nhãn phím tắt; tìm thư viện/mobile vẫn có submit40px. Command Palette vẫn có cho các thao tác hiện hữu.
- `.saas-card`, `.edm-document-card` và panel có semantics thẻ tương tác (`a/button/role=button/data-interactive=true`) đổi viền primary 38%, shadow primary 14%, nâng 2px khi có hover và cho phép motion; không nâng toàn bộ form/panel đọc tài liệu. Không còn overlay `[data-spotlight]`, handlers RAF hoặc `lib/surface-motion.ts` không được dùng.
- Nền dùng `FloatingShapesBackground` và CSS Module riêng: 14 hình viền (5 tròn, 5 vuông bo4px, 4 tam giác SVG), kích thước16–64px, thời lượng12–28s, delay âm và drift±30px. Thông số phân bố cố định để SSR/hydration và đổi route không sinh ngẫu nhiên lại. Chỉ transform/opacity, không thêm thư viện; mobile dưới768px giữ7 hình phủ đều chiều ngang. Tab ẩn tạm dừng bằng visibilitychange; Focus bỏ component, reduced motion/low bandwidth/high contrast/forced colors ẩn nền. Đã thay nền lưới/quầng sáng cũ để không chồng hiệu ứng. Nền sáng #F8F7FF, tối #0F0B1F; header blur10px với opacity.8/.85, card opacity.9/.85. Hero và kích thước bố cục giữ nguyên. Cập nhật14/12/2026.

Reduced-motion được hợp nhất thành một khối cuối globals.css: tắt chuyển động trang, particles, confetti và ambient, giữ pulse chỉ đổi opacity cho trạng thái xử lý; data saver/high contrast vẫn ưu tiên tắt. Chỉ còn một khai báo evidence highlight, bỏ keyframe reference pulse không dùng. Nhãn vuốt Flashcard cách đỉnh16px. Quiz đã có Celebration cho điểm>=80%, giữ một instance và eventId theo session để không bắn lặp.

## 9. Tiếp nhận đánh giá web và ranh giới tính năng

Tab Mindmap mở ngay `DocumentMindmap`, tải tổng quan read-only, ưu tiên sơ đồ accepted đã có. Bố cục dùng Dagre (`@dagrejs/dagre`) và giữ nguyên node/concept ID, không tự suy quan hệ. Sơ đồ tri thức có nút đổi ngang/dọc, kéo node, tìm kiếm và nạp thêm theo nhóm 60 node thay giới hạn cứng 18. Sơ đồ bố cục có liên kết trang, zoom/minimap và danh sách đề mục mở sẵn; giữ mức zoom ban đầu đủ đọc thay co mọi chữ về vài pixel trên mobile.

Màn hình `/account` đổi mật khẩu qua API hiện hành, autocomplete đúng current/new-password, xác nhận hai lần và đăng nhập lại sau khi thu hồi phiên cũ. Nút tài khoản trên header/menu mobile dẫn tới màn hình này. Cảnh báo mật khẩu rò rỉ do trình quản lý mật khẩu của Cốc Cốc; ứng dụng không tắt cảnh báo bảo mật trình duyệt. Người dùng cần cập nhật bản mật khẩu đã lưu.

Đã giảm blur trên card, bỏ Slate override ở các màn được đánh giá và bỏ thủ thuật font-size:0 trên nút mobile. Icon Focus/chia sẻ riêng, nhãn sr-only, vùng bấm mobile 44px. Reader đặt chỉ dẫn chuyển “Đọc văn bản” phía trên khung PDF, không ép PDF và chỉ dẫn nằm cạnh nhau.

Các đề xuất sau **chưa triển khai trong vòng sửa này**, thuộc lộ trình Product/Integration của Đại: đồng bộ ghi chú/SM-2 đa thiết bị, PDF.js với selectable text layer trực tiếp trên PDF gốc, và transport SSE. Hiện SM-2/ghi chú là localStorage; selection/highlight dùng bản văn bản đã trích xuất. Hiệu ứng typing chạy sau khi nhận câu trả lời, không phải token streaming thật. SSE cho câu trả lời AI cần giao thức chỉ công bố nội dung đã qua kiểm định, phối hợp contract với Huy; không stream nội dung chưa qua gate.

### Chỉnh nền hình khối bay lên

- Toàn bộ mã component: `frontend/components/floating-shapes-background.tsx`; thay số phần tử trong `FLOATING_SHAPES` để đổi số lượng. Bảy hình đầu là bản mobile, được rải từ3% đến89%.
- Mỗi hình có `size`, `left`, `duration`, `delay`, `drift`, `color`, `opacity`; tăng duration để bay chậm hơn. Giữ nhóm hình lớn chậm hơn nhóm nhỏ và delay âm khác nhau.
- CSS riêng: `frontend/components/floating-shapes-background.module.css`. Đổi `nth-child(n + 8)` để chỉnh số hình mobile; màu tối nằm ở `DARK_COLORS`, opacity tối được giới hạn.25–.4.
- Bật/tắt toàn bộ bằng điều kiện render trong `site-shell.tsx`; lớp `.edm-ambient-bg` tiếp tục nhận chính sách trợ năng chung. Màu trang/header/card thuộc `globals.css`; không cần sửa nội dung từng trang.

Kiểm tra vòng nền hình khối14/12/2026: `npm test`110/110, `npm run lint:types` và `npm run build` pass. Cốc Cốc8 lượt (trang chủ/đăng nhập ×390/1440px ×sáng/tối): hình khối chuyển động, mobile7/desktop14; pause/resume theo visibility; reduced motion/data saver/high contrast/Focus ẩn nền. Rect main/header/hero/page trước và sau khớp hoàn toàn, không tràn ngang hoặc runtime exception. Ảnh chụp đợi entrance animation cũ hoàn tất để đánh giá đúng độ tương phản; hero không bị hình khối phủ lên. Nhật ký/ảnh: `tmp/floating-shapes-review/`; code đầy đủ: `output/patches/floating-shapes-background.patch`. Chỉ chạy frontend để xem hiệu ứng, không gọi AI hoặc đổi cấu hình backend.

## Mindmap nhiều đề mục — mở theo nhánh (14/12/2026)

`lib/mindmap-branches.ts` giới hạn mặc định **6 nhánh**. Tổng quan bố cục có hơn 6 đề mục được gom theo trang hoặc nhóm trang; mở một nhóm mỗi lượt, phân trang tối đa 6 đề mục con. Mặc định tối đa 6 cạnh gốc; khi mở nhóm tối đa 12 cạnh. Đây là nhóm trình bày, không tạo concept/quan hệ/BKT giả. API tổng quan vẫn giới hạn 24 đề mục; không khẳng định đã phủ mọi chủ đề của PDF lớn.

Mindmap tri thức dày (>12 node hoặc >16 cạnh) mở theo concept trọng tâm với tối đa 6 **cạnh gốc** mỗi trang, giữ hướng/ID/evidence. Có tìm node, chọn trọng tâm, phân trang và tùy chọn xem toàn bộ liên kết. Danh sách nguồn vẫn truy cập được; không xóa cạnh khỏi artifact hoặc gộp concept theo nhãn. Cạnh bố cục mảnh, bớt nhãn lặp; node có full-title khi hover.

Kiểm thử thực tế tài liệu 123 trang: API vẫn có 24 cạnh bố cục; mặc định UI còn 1 cạnh vì 24 đề mục hiện có đều ở trang 1, mở nhóm có 7 cạnh và chuyển trang để đọc tiếp. Không phải UI đã khám phá 123 trang thành 24 chương. PDF phép nhân 3 trang: mặc định 3 cạnh, mở nhóm 9 cạnh. Cả 390/1440px × sáng/tối không tràn ngang hoặc lỗi JavaScript trong 40 lượt xem.

Đã hạ giới hạn zoom tổng quan xuống0.15 để `fitView` không cắt nhánh trên390px. Sau production build mới,8ca kiểm tọa độ node (2PDF ×2viewport ×đóng/mở) đều nằm trọn khung; có nút zoom/pan và danh sách để đọc nhãn nhỏ.

## Thẻ trả lời bị lặp, nét cong và Quiz tự động — 14/12/2026

- Bộ thẻ lọc thêm lỗi câu trả lời trùng câu hỏi hoặc chỉ chép lại chủ thể của câu hỏi “là gì/nghĩa là gì”. Có thông báo số thẻ cũ bị ẩn; giữ nguyên lịch sử và nguồn để kiểm tra. Chỉ thẻ accepted, có nội dung hai mặt khác nhau và không trùng cả cặp mới vào bộ học. Không tự viết lại đáp án đã lưu.
- Tổng quan Mindmap dùng cạnh Bézier (`type: default`) như trước; giữ nguyên nhóm6nhánh, phân trang, zoom/pan, danh sách và liên kết nguồn. Chỉ đổi cách vẽ đường nối, không thêm quan hệ tri thức.
- Quiz có **Tạo trắc nghiệm tự động** ở trên: chọn số câu và xác nhận xử lý AI; đề mục lấy từ PDF, không bắt nhập chủ đề/nội dung. Phần **Tự chọn chủ đề (tùy chọn)** nằm bên dưới, có thể mở khi cần. Cả hai dùng cùng ngân hàng đạt gate, vòng tạo có giới hạn/dừng, chấm server và BKT như cũ; không tự bắt đầu paid generation khi mở trang.
- Kiểm thử Cốc Cốc390/1440px ×sáng/tối; thẻ cũ lặp bị ẩn, cạnh có đường cong thật, nút tự động bật sau consent dù hai ô chủ đề/nội dung trống. Một yêu cầu Quiz tự động thật trả200 nhưng cần review nên không công bố; một Flashcard mới accepted và hai mặt khác nhau. Xem06 để phân biệt UI pass với chất lượng AI.

## Kiểm soát lượt tạo Quiz không có tiến triển — 14/12/2026

`lib/quiz-generation.ts` điều phối batch và đếm mức tăng thật của ngân hàng từ server. Sau 3 request liên tiếp không có thêm câu hợp lệ, tự dừng; một response accepted nhưng trùng câu cũ vẫn tính là không tăng. Có thống kê ngân hàng tăng, needs_review, rejected, lượt trùng và đoạn nguồn thiếu dữ kiện. Tăng thật sẽ reset streak; giữ nút dừng sau request hiện tại và giới hạn tối đa 60 request.

Chế độ tự động nhận mã lỗi ổn định qua `ApiError.code` để bỏ qua scope `mcq_no_answerable_objective` rồi thử đề mục tiếp theo. Không dựng artifact rejected giả. Chế độ chọn chủ đề thủ công vẫn báo rõ thiếu nguồn cho phạm vi đã chọn. Query không còn luân phiên các yêu cầu quan hệ/quy trình không phù hợp mọi PDF. Điều hướng sang tài liệu khác dừng lượt tiếp theo và không ghi số lượng cũ vào tài liệu mới.
