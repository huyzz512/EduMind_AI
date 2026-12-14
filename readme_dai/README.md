# EduMind AI — tài liệu Product & Integration

Tài liệu phần **Phạm Quốc Đại — Full-stack / Product & Integration Lead**.
Đối chiếu mã nguồn ngày **14/12/2026**. Đọc theo nhu cầu dưới đây; không cần lần theo lịch sử các “Bước” hoặc chép các gói vá cũ.

## Mục lục

| Tài liệu | Nội dung | Khi cần đọc |
| --- | --- | --- |
| [01 · Kiến trúc và phạm vi](01_KIEN_TRUC_VA_PHAM_VI.md) | Thành phần, quyền sở hữu, nguồn dữ liệu, migration | Làm quen dự án hoặc phân công |
| [02 · Cài đặt và vận hành](02_CAI_DAT_VA_VAN_HANH.md) | Local Windows, Docker, cấu hình, worker, cập nhật | Chạy ứng dụng |
| [03 · Backend và tích hợp AI](03_BACKEND_VA_TICH_HOP_AI.md) | API, auth, pipeline, BKT, review, cộng đồng | Sửa API hoặc nối AI service |
| [04 · Frontend và trải nghiệm](04_FRONTEND_VA_TRAI_NGHIEM.md) | Reader, Quiz, Flashcard, Mindmap, Dashboard, motion | Phát triển/kiểm tra giao diện |
| [05 · Tối ưu LLM](05_TOI_UU_LLM.md) | Budget, dedupe, compact references, cache, routing, telemetry | Kiểm soát ngữ cảnh và chi phí |
| [06 · Kiểm thử và xử lý sự cố](06_KIEM_THU_VA_XU_LY_SU_CO.md) | Lệnh test, tiêu chí nghiệm thu, chẩn đoán lỗi | Kiểm tra trước bàn giao |
| [07 · Bàn giao Huy](07_BAN_GIAO_HUY.md) | Prompt trao đổi và đầu ra cần từ Data & AI Lead | Phối hợp phần AI/research |
| [08 · Prompt PDF kiểm thử](08_PROMPT_PDF_KIEM_THU.md) | Đặc tả nguồn nhiều chương, relation, Unicode và bảng tham chiếu riêng | Tạo corpus test mới |
| [09 · Hướng dẫn chạy web](09_HUONG_DAN_CHAY_WEB.md) | Các bước chạy trên máy Đại, đăng nhập, restart/stop và sửa lỗi | Mở web để sử dụng |

## Quy ước tài liệu

- Hướng dẫn lệnh dùng **PowerShell**, bắt đầu ở thư mục gốc repo nếu không ghi khác.
- Cấu hình thật thuộc `.env` của môi trường; tài liệu chỉ nêu tên biến và giá trị minh họa. Không đưa secret vào frontend/Git.
- Code, migration và contract là nguồn đối chiếu chính: [backend](../backend/app/), [frontend](../frontend/), [migrations](../database/migrations/versions/), [AI integration contract](../docs/ai/INTEGRATION_CONTRACT.md).
- `fixture_test`, model thật và benchmark có gán nhãn là các mức kiểm chứng khác nhau. Một test pass không chứng minh chất lượng AI trên PDF thật.
- Khi sửa tính năng, cập nhật tài liệu theo chủ đề tương ứng. Khi đổi quy trình chạy, sửa **02**; khi đổi kiểm thử, sửa **06**. Không tạo thêm README hotfix hoặc bản hướng dẫn chạy trùng lặp.

## Thông tin cần biết trước khi chạy

Migration mới nhất trong cây mã được đối chiếu là **0015_community_library**. Luôn chạy `upgrade head`, không chọn revision từ hướng dẫn lịch sử.
Pipeline V2 được bật bằng feature flags và worker riêng; bật AI Pipeline v2 không tự chứng minh model/worker đã sẵn sàng.
Các giới hạn AI còn lại được ghi tại **03**, **04** và prompt **07**.
