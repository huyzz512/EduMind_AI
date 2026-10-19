# EDUMIND AI — BỘ CẬP NHẬT GIAO DIỆN

Bộ cập nhật Frontend dùng cho dự án EduMind AI đã ghép mã Bước 6–12.
Chỉ có file giao diện Next.js/React, CSS và một bài kiểm tra contract; không có Backend, AI Core, dữ liệu CSDL hoặc file môi trường.

## 1. Những giao diện được làm lại

- Navbar responsive: logo mới, mục Tài liệu/Tổng quan, menu di động, nút đăng xuất.
- Trang chủ: hero gradient xanh navy–teal, giới thiệu 3 khả năng, CTA đăng ký.
- Trang Đăng nhập/Đăng ký: mẫu form rõ ràng, responsive, thông báo lỗi giữ nguyên.
- Thư viện tài liệu: hero, thống kê, thẻ tài liệu, tìm kiếm, upload PDF, trạng thái rỗng.
- Chi tiết PDF: tiêu đề, trạng thái xử lý, nội dung theo trang/đoạn, thao tác làm mới.
- Tìm kiếm nguồn: ô truy vấn và các thẻ kết quả gọn, không hiện chuỗi debug/chunk ID cho người học.
- Tạo học liệu: chọn Tóm tắt/Thẻ ghi nhớ/Sơ đồ, flashcard lật, hiển thị tham chiếu nguồn.
- Quiz: bộ chọn số câu, tạo câu hỏi, đáp án dạng thẻ, kết quả và ôn tập.
- Dashboard: header nổi bật, KPI, biểu đồ, kiến thức nên ôn và lịch sử Quiz.
- ReactFlow: sửa lỗi import theo named export của @xyflow/react v12.

Các chuỗi mô tả dành cho người lập trình đã được bỏ khỏi giao diện, chẳng hạn:
"Bước 7: pgvector + AI Core retrieval..." và
"MÔ PHỎNG / fixture: không phải AI thật · DQS 1.000".

LƯU Ý: Nếu API trả `fixture_test`, màn hình vẫn hiện thông báo ngắn gọn rằng kết quả là thử nghiệm; không được trình bày dữ liệu giả lập như AI thật. Không đưa DQS và thông tin model kỹ thuật ra giao diện phổ thông.

## 2. Cách chép vào dự án trên Windows

1. Sao lưu các file Frontend đang làm riêng (VD: copy toàn thư mục `frontend` sang thư mục backup).
2. Giải nén ZIP, **chép thư mục `frontend` trong ZIP vào `E:\java1\EduMind_AI-main`** và hợp nhất; KHÔNG tạo `frontend/frontend`.
3. Nếu đã tự sửa các file được liệt kê, dùng tính năng **Compare Selected** trong VS Code để đối chiếu trước khi ghi đè.
4. KHÔNG xóa/thay: `frontend/.env.local`, `backend/.env`, `.env.docker`, `ai_core`, `database`, PDF đã tải lên.
5. Không cần thay đổi/migrate PostgreSQL; không cần cài thêm thư viện UI.

## 3. Chạy Frontend trực tiếp

Trong CMD:

```bat
cd /d E:\java1\EduMind_AI-main\frontend
npm.cmd install
npm.cmd run test:contracts
npm.cmd run lint:types
npm.cmd run build
npm.cmd run dev
```

Truy cập http://127.0.0.1:3000.

Nếu giao diện chưa đổi, dừng dev server rồi xóa cache (không xóa mã nguồn):

```bat
rmdir /s /q .next
npm.cmd run dev
```

## 4. Nếu đang chạy bằng Docker Compose Bước 12

Từ thư mục gốc:

```bat
cd /d E:\java1\EduMind_AI-main
docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --build
```

Docker build lại Next.js từ code Frontend. Mở http://127.0.0.1:3000 và nhấn Ctrl+F5.
Không cần chạy `npm.cmd run dev` đồng thời nếu Docker đã chiếm cổng 3000.

## 5. Kiểm thử đã thực hiện và giới hạn

- Kiểm tra cú pháp của 20 file `.ts/.tsx` liên quan: không có lỗi cú pháp.
- `node --test tests/contracts.test.mjs`: **10/10 đạt** trong môi trường tạo gói.
- Chưa thể chạy `next build`/`tsc --noEmit` trong môi trường tạo gói do không tải được dependencies từ npm registry. Cần chạy trên máy Windows như phần 3.
- Không thay đổi API, DB schema, JWT storage, AI Core hoặc các quyết định của Quality Gate.

Nếu TypeScript báo lỗi trong file bạn đã sửa riêng sau Bước 12, gửi nguyên thông báo lỗi và đoạn code import trong file đó để đối chiếu.
