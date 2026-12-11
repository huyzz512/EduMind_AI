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

- Header chính **52px** (gồm border); tìm kiếm có nút submit thực trên desktop và trong menu mobile; thanh tài liệu gộp tên/metadata/trạng thái/làm mới, nối trực tiếp dải tab. Desktop có sticky header; mobile bố trí gọn theo chiều rộng và giữ tab cuộn ngang.
- Reader bỏ tiêu đề lặp, gộp trang/zoom/tìm kiếm/trợ lý vào toolbar khoảng 42px trên desktop. Mobile giữ vùng chạm lớn và cuộn ngang toolbar; vùng PDF/text không bị thu nhỏ theo toàn bộ số nút.
- Hero có aurora/dot grid; Live Preview cho thử 3 chế độ với **dữ liệu minh họa**, không gọi generation hay tạo điểm BKT giả cho người dùng.
- Upload hỗ trợ kéo thả một PDF, dùng chung validation với chọn tệp. Glow khi drag, laser scan chỉ ở trạng thái upload/xử lý thực; stepper giữ 5 mốc, bổ sung beam SVG và particles theo hướng responsive.
- Deck giữ 2 lớp thẻ trang trí và lật 3D; `SwipeCard` dùng Framer `drag="x"`, MotionValue cho độ xoay/stamp ĐÃ NHỚ–CẦN ÔN và lực trả thẻ. Không cập nhật React state theo từng pointer move; bỏ handlers kéo/tilt thủ công. Vuốt bị hủy không ghi lịch ôn; không lật nhầm do click tổng hợp sau drag.
- Mindmap chỉ chạy stroke-dashoffset trên cạnh của nhánh hover/chọn; vẫn giữ evidence và smooth pan/zoom. Pill điều hướng dùng anchor/ARIA hiện hữu; spotlight trên Bento và đáp án không chặn click/focus.
- `canvas-confetti` quản lý canvas riêng qua portal; cleanup dùng `reset()`, không tự viết vòng vật lý. Chạy khi Quiz ≥80% hoặc mốc streak, tắt khi reduced motion/data saver. Icon dùng import tĩnh từ `lucide-react`, giữ API `UiIcon`.
- Admin hiển thị tỷ lệ **sự kiện cache / (cache + generation calls gồm retry)**; đây không phải tỷ lệ logical request. Provider cached input token là chỉ số riêng. API hiện chưa có token tiết kiệm đối chứng hoặc cache metrics theo job/tài liệu: badge V2 ghi chưa có số liệu/chưa đo, không suy ra từ budget hay cache hits.

## 6. Thành phần motion và định vị nguồn

- `MotionNav` dùng `LayoutGroup` riêng mỗi nav và `layoutId="active-nav-pill"` / `"doc-tab-pill"`; pill nằm trong link `aria-current`, không còn observer đo kích thước. Quiz dùng `AnimatePresence` và `QuestionFrame`; state đáp án nằm ngoài phần chuyển cảnh, fieldset đang thoát có `inert`.
- `StudyDialog` giữ native dialog/focus trap/top layer, dùng Framer cho mở/đóng 250ms; evidence drawer dùng cùng primitive. `useLibraryMotion` gộp reduced motion với tùy chọn tiết kiệm dữ liệu.
- Reader/drawer nhận chunks qua API có AbortSignal/deadline hiện hành. `readerPageBlocks` chỉ gắn `data-chunk-id` với exact spans đã kiểm tra raw/chunk substring; overlap không nhân đôi nội dung. Vị trí nguồn dùng raw offset, còn display có thể gộp dòng; giữ khoảng trắng giữa các segment. Chunk thiếu mapping hiển thị giới hạn, không tự gắn ID lên toàn trang.
- Thư viện bỏ banner lớn, thu nhỏ stats; tìm kiếm và hai bộ lọc gọn trên mobile. Thanh tài liệu giữ tên/trạng thái/làm mới cùng hàng, tab ngay dưới; các thao tác phụ xuống hàng khi cần.
- Next 15 dùng PostCSS 8.x đã vá qua `overrides.next.postcss`; khi đổi Next phải kiểm tra lại override, build và `npm audit`, không dùng `audit fix --force` để nhảy major vô tình.
