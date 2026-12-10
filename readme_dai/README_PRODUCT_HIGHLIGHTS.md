# EduMind AI — Đại: Product Highlights

> Cập nhật tiếp theo: [BKT V2, bảo mật và Compact UI — 11/12/2026](README_COMPACT_FULLSTACK.md).

Bản tiếp nối motion/integration ngày 10/12/2026. Chỉ thay đổi lớp sản phẩm, frontend và
adapter/API backend. Không thay đổi file, thuật toán, schema, tham số hoặc ngưỡng trong `ai_core/`.
Không có migration mới và không tự gọi AI trả phí khi mở trang.

## Các tính năng

1. **Dẫn chứng chéo và Split-View.** Nút “Xem dẫn chứng gốc” xuất hiện sau khi chấm Quiz,
   trên mặt sau flashcard và trong panel chi tiết node mindmap. Drawer bên cạnh dùng lại
   `DocumentReader`, tới trang nguồn và pulse đoạn trích khớp. Esc đóng drawer, giữ bài đang làm
   và trả focus về nút mở; việc đối chiếu không ghi đè tiến độ đọc chính.
2. **Mindmap BKT.** Ghép chính xác `concept_id` với mastery/category do API trả về, hiển thị vòng
   tiến độ, nhãn và màu. Node chưa có kết quả ghi “Chưa có BKT”, không gán 0%. Node yếu nhất có
   pulse nhẹ. Spotlight tìm được cả tên tiếng Việt không dấu; zoom, minimap và viewport tự căn
   lại khi đổi kích thước màn hình. Mỗi node có liên kết luyện Quiz; panel có thêm liên kết ôn thẻ.
3. **Chọn văn bản và Command Palette.** Trong chế độ “Đọc văn bản”, bôi đen >15 ký tự để tra cứu
   ngữ cảnh hoặc tự lưu ghi chú/thẻ. Ctrl/Cmd+K hoặc nút kính lúp trên header mở tìm nhanh;
   kết quả có nút nhảy đến nguồn. Mặc định chỉ retrieval; trả lời AI bên ngoài cần đánh dấu đồng ý.
4. **Focus Studio và ưu tiên ôn tập.** Focus Mode ẩn header/footer và phần giới thiệu tài liệu,
   mở rộng vùng học. Space lật thẻ; 1/2 đánh dấu thẻ; 1–4 chọn đáp án; mũi tên chuyển nội dung;
   Esc đóng hộp thoại trước rồi mới thoát Focus. Dashboard ghép thẻ đã đánh dấu “Chưa nhớ” với
   concept BKT có câu hỏi đã accepted; một lần bấm mở đúng thẻ hoặc tạo phiên Quiz đã lọc.

Motion tương tác 150–300ms, curve `cubic-bezier(0.22, 1, 0.36, 1)`. Reduced motion tắt animation
CSS và thời lượng zoom/scroll. Native dialog giữ focus trong hộp thoại. Các request mới dùng
AbortController và deadline transport hiện có; đóng dialog/đổi query sẽ hủy request và bỏ kết quả cũ.

## Tích hợp và dữ liệu

- API mới: `GET /learning/documents/{document_id}/artifacts/{artifact_id}/sources`.
  Backend kiểm tra owner, artifact accepted, revision PDF, chunk thuộc cùng tài liệu,
  offsets, page range và quote khớp nguyên văn trước khi trả các field dẫn chứng cho phép.
  Không trả payload câu hỏi hay đáp án từ endpoint này.
- Khi tạo/review lại học liệu v1, adapter lưu snapshot evidence vào `quality_json` hiện hữu.
  Artifact cũ không có metadata hiển thị thông báo thiếu tọa độ, cho phép đọc PDF đối chiếu,
  không đoán trang hoặc tái tạo quote từ mã evidence. Không tự backfill bằng inference có phí.
- `source_artifact_id` chỉ được thêm vào kết quả Quiz sau nộp bài. Payload trước nộp vẫn không
  có answer key, giải thích hoặc thông tin đáp án đúng.
- `concept_id`/`topic` là bộ lọc tùy chọn trong API tạo/recommend Quiz. Bộ lọc concept dùng
  **primary concept** để đúng giới hạn cập nhật BKT hiện hành. Chỉ thu hẹp pool accepted trước
  khi gọi nguyên bộ chọn của AI Core; không sửa policy, xác suất hoặc thuật toán.
- API mới: `GET /quiz/me/review-targets`, chỉ đọc BKT của người đang đăng nhập và ghép với
  MCQ accepted thuộc tài liệu họ sở hữu. Không có câu hỏi hợp lệ thì không giả tạo mục luyện.
- Hàng đợi ưu tiên thẻ có dấu `review`, rồi BKT tăng dần. Trạng thái null nghĩa là chưa biết BKT.
  Thẻ chưa đánh dấu hoặc chưa accepted không được giả thành “cần ôn”. Tải các thư viện có dấu
  review theo lô tối đa 4 request đồng thời, không gọi generation.
- Ghi chú/thẻ tự tạo là nội dung cá nhân, lưu theo user trên trình duyệt sau thao tác Lưu rõ ràng;
  tối đa 100 mục, mặt trước 500 và nội dung 2000 ký tự. Có thể xóa; lỗi storage được báo.
  Chúng được trình bày riêng, không gán Quality Gate accepted hoặc cập nhật BKT.
- Việc chọn văn bản áp dụng cho bản trích xuất. Native PDF viewer không cung cấp vùng bôi đen
  cho ứng dụng; dùng nút “Đọc văn bản”. Quote không có vị trí duy nhất trên trang sẽ được báo rõ.
- V2 giữ luồng riêng, tận dụng `source_pages` để đối chiếu trang; không gán BKT v1 cho ID không khớp.

## File chính

| Nhóm | File |
| --- | --- |
| State / dialog | `frontend/components/study-provider.tsx`, `study-dialog.tsx`, `evidence-drawer.tsx`, `evidence-button.tsx` |
| Tìm nhanh / ghi chú | `frontend/components/command-palette.tsx`, `quick-note-dialog.tsx`, `personal-notes.tsx` |
| Học tập | `frontend/components/document-{reader,quiz,flashcard-deck,learning,retrieval,detail,v2-lab}.tsx`, `learning-mindmap.tsx` |
| Focus / Dashboard | `frontend/components/site-shell.tsx`, `priority-review.tsx`, `frontend/app/dashboard/page.tsx`, `frontend/app/globals.css` |
| Helpers | `frontend/lib/{reader-navigation,mindmap-display,learning-local,study-shortcuts,api,types}.ts`, `frontend/components/motion-primitives.tsx` |
| Backend | `backend/app/services/{learning_sources,learning,quiz}.py`, `backend/app/api/v1/endpoints/{learning,quiz}.py`, `backend/app/schemas/quiz.py` |
| Tests | `frontend/tests/product-highlights.test.mjs`, `flashcard-deck.test.mjs`, `backend/tests/{test_learning,test_quiz}.py` |

## Kiểm thử và chạy local

Frontend: `npm test` **86/86 pass**; `npm run lint:types` và `npm run build` thành công.
Backend: **173/173 pass**, gồm PostgreSQL concurrency/migration trên cluster tạm riêng.
Browser smoke dùng API fixture riêng ở 1440px/390px; không gửi PDF thật hoặc gọi model trả phí.
Đã kiểm tra riêng development có React Strict Mode: dialog không tự đóng khi effect mount lại,
Esc gỡ dialog khỏi DOM và Ctrl/Cmd+K mở được hộp thoại tiếp theo.
Ảnh và kết quả kiểm tra ở `tmp/product-ui-review/` (không commit).

```powershell
# Từ thư mục gốc, PowerShell
Push-Location frontend
npm.cmd test
npm.cmd run lint:types
npm.cmd run build
Pop-Location

$env:EDUMIND_TEST_POSTGRES_BIN = 'C:\Program Files\PostgreSQL\18\bin'
.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp=tmp/pytest-highlights-local
Remove-Item Env:EDUMIND_TEST_POSTGRES_BIN
```

Thay đường dẫn PostgreSQL nếu máy khác; bỏ biến opt-in thì 8 test PostgreSQL skip.
Xem UI local: trong `frontend/`, chạy `npm.cmd run dev -- --port 3001` nếu Docker đang chiếm 3000.

## Đưa vào Docker

Cần cập nhật **backend và frontend cùng nhau** vì có API nguồn và review-targets mới.
Không thay `.env.docker`, feature flag, secret hay volume khi áp dụng code.

```powershell
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 config --quiet
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 build migrate frontend
docker compose --env-file .env.docker -f infra/docker/compose.full.yml --profile v2 up -d
```

Smoke thủ công: mở mặt sau thẻ → xem nguồn → Esc; mở mindmap → tìm node → luyện Quiz;
bôi đen bản văn bản → tạo thẻ cá nhân; Ctrl/Cmd+K → hỏi → bấm trích dẫn; bật Focus → thử phím tắt;
đánh dấu thẻ cần ôn → Dashboard → “Bắt đầu ôn ngay”. Kiểm tra thêm trên màn hình 390px và reduced motion.
Chưa thực hiện OpenAI/BGE trả phí end-to-end, load test hoặc cập nhật container đang chạy trong lượt này.
