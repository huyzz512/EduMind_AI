# Đo lường AI và chuẩn bị đánh giá độc lập

## Các phần đã nối vào ứng dụng

- `/admin` có báo cáo sử dụng AI theo 1/7/30/90 ngày. Backend kiểm tra role admin ở `/api/v1/admin/ai-usage`; dữ liệu trả về chỉ là tổng hợp, không có user ID, prompt, nội dung PDF, đáp án hay raw trace.
- Mỗi lần gọi HTTP tạo nội dung được ghi riêng, gồm retry, timeout, lỗi HTTP và kết quả HTTP 200 chưa hoàn chỉnh. Token đếm bằng `countTokens` được ghi riêng; kết quả đếm không bị cộng nhầm vào token đã dùng để sinh nội dung.
- Token đầu vào, cache, đầu ra và suy luận lấy từ `usageMetadata`. Không có usage thì để chưa đo. Không suy ra số token từ độ dài ký tự.
- Callback lưu nhật ký dùng transaction riêng; rollback kết quả generation không xóa lịch sử đã gọi AI. Lỗi database ở sink được ghi cảnh báo cố định và không tự gọi lại provider. Nhật ký vẫn có thể thiếu khi database hỏng hoặc tiến trình chết trước khi kịp ghi; không dùng nó như hóa đơn thanh toán.
- Học liệu v1, hỏi đáp v1, preparation và generation v2 đã có scope ghi usage. Lệnh thử provider trực tiếp ngoài các scope này không tự gán vào tài khoản người học.
- Kết quả v2 có trang nguồn để mở trình đọc đúng trang, lý do Quality Gate đã được lọc thành thông báo cố định và mindmap có đồ thị từ các cạnh có evidence. Chỉ nội dung accepted được hiển thị; đáp án MCQ vẫn giữ đến khi nộp bài.

Migration: `0011_provider_usage`, chỉ thêm bảng/index. Không backfill usage cũ từ các JSON có khả năng lặp metadata.

## Đơn giá và giới hạn của ước tính

Mặc định `AI_USAGE_PRICES_USD_JSON={}`: giao diện hiển thị chi phí chưa đo. Quản trị viên có thể cấu hình JSON theo exact model ID, với các trường:

```text
effective_date                ngày bắt đầu áp dụng (YYYY-MM-DD)
input_per_million             USD / 1 triệu token đầu vào không cache
output_per_million            USD / 1 triệu token đầu ra, gồm phần suy luận
cached_input_per_million      USD / 1 triệu token đầu vào cache, có thể để thiếu
```

Không có đơn giá hardcode trong ứng dụng. Chỉ điền mức giá đã xác minh cho đúng model/tier, không lấy số trong test làm giá thật. Đây là ước tính theo cấu hình của operator, chưa tính thuế, chiết khấu hoặc các dịch vụ khác. Nếu đơn giá thay đổi trong khoảng báo cáo, cần chia cửa sổ thời gian phù hợp; chưa có lịch sử nhiều mức giá cho một model. Lượt trước `effective_date`, thiếu usage hoặc thiếu đơn giá cache sẽ không có ước tính.

P95 ở báo cáo là độ trễ từng lượt provider, không phải P95 end-to-end của job hay kiểm thử tải. Job v2 lưu riêng `generation_latency_ms` cho các run mới.

## Xuất prediction để người chấm

Chạy operator CLI trong môi trường backend đã migrate, từ `backend/`:

```powershell
python -m app.services.v2_evaluation_export ../data/exports/v2-review-001 --owner-id OWNER_ID --experiment-id v2-review-001 --source-type born_digital
```

`OWNER_ID` là người sở hữu tài liệu được phép đưa vào đánh giá. Có thể thêm nhiều `--job-id JOB_ID` để thu hẹp mẫu. Giới hạn mặc định 200 run, tối đa 1000; nếu vượt giới hạn công cụ từ chối thay vì âm thầm cắt mẫu. Phải chọn `source-type` đúng nhóm PDF đang xuất. Không tự chạy inference, không tải mô hình và không ghi đè thư mục đã có.

Đầu ra:

- `manifest.json`: prediction có hash, model/prompt, trạng thái Quality Gate và danh tính nguồn.
- `draft_reviews.json`: hàng đợi chấm với điểm/nhãn còn trống.
- `export_metadata.json`: số lượng, các record bị bỏ do stale/corrupt và giới hạn phép đo.
- `qa_review_bundle.json` và `qa_review.html`: gói chấm QA có câu hỏi, nguồn và
  biểu mẫu offline. Quy trình nhập nhãn, gold có hash và hiệu chỉnh ngưỡng ở
  [QA_HUMAN_REVIEW.md](QA_HUMAN_REVIEW.md).

Thư mục này chứa nội dung học liệu và có thể có đáp án MCQ: giữ riêng ở `data/exports/` đã được Git ignore, không đưa lên public endpoint. Run cùng PDF hash luôn được đưa vào cùng development/test split. Người lập bộ dữ liệu vẫn cần kiểm tra các tài liệu gần trùng về nội dung. Export snapshot này chưa phải thí nghiệm A/B được kiểm soát.

Prediction chưa được người chấm xác nhận luôn có `gold_annotation_status=draft`, `reviews=[]`. Các giá trị latency cũ hoặc latency chia theo từng câu trong batch chưa biết sẽ để null. Các run thất bại không có artifact được đếm trong vận hành, không thể giả thành prediction hoàn chỉnh.

## Hoàn thiện đánh giá

1. Người chấm đọc nguồn, xây gold annotation độc lập và lưu file có SHA-256. Điền annotator ref, timestamp có timezone, `gold_ref` và `gold_sha256` vào case đã kiểm tra.
2. Chấm đúng prediction fingerprint và rubric `v2-human-1`, bổ sung `HumanReview` hợp lệ vào `reviews`. MCQ cần điểm ambiguity/distractor; mindmap cần coherence/relationship. Không sao chép trạng thái accepted thành nhãn human quality.
3. Chạy offline từ repository root:

```powershell
python -m edumind_ai_core.v2.evaluation data/exports/v2-review-001/manifest.json data/exports/v2-review-001-report
```

Công cụ kiểm tra hash prediction, gold file, rubric, split và đối chiếu nguồn trước khi viết report vào thư mục mới. Khi chưa có human-reviewed gold, độ đúng và unsupported-claim rate vẫn chưa đo; không tự duyệt production release.

## Thứ tự tiếp theo

QA hybrid và reranker cục bộ đã được nối trong [QA v2 preview](QA_V2_PREVIEW.md), có feature flag riêng và kiểm tra mô hình trước khi nhận job. Bước tiếp theo là gold review tiếng Việt, hiệu chỉnh ngưỡng trên development set và kiểm thử tải trước khi xét phát hành. BKT v2 và OCR dài/phức tạp đi sau phần này; chưa tự đồng bộ BKT.
