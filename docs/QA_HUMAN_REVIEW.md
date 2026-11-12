# Chấm QA tiếng Việt và hiệu chỉnh ngưỡng

Quy trình này dùng câu hỏi/câu trả lời đã lưu, không gọi Gemini, không tự tạo
nhãn người chấm và không thay đổi ngưỡng ứng dụng. Gói chấm chứa nội dung PDF
riêng; lưu trong `data/exports/` hoặc nơi riêng tư tương đương.

## 1. Xuất gói cho người chấm

Trong môi trường backend, xuất các job của **đúng người sở hữu đã được phép**:

```powershell
python -m app.services.v2_evaluation_export ../data/exports/qa-vi-001 --owner-id OWNER_ID --experiment-id qa-vi-001 --source-type born_digital --job-id JOB_ID
```

Có thể lặp `--job-id` để chọn nhiều câu hỏi. Chọn một run cho mỗi câu hỏi/PDF,
bao gồm câu có bằng chứng, câu không thể trả lời, nhiều chủ đề và cách hỏi.
Không chọn riêng các câu Quality Gate chấp nhận. Bộ PDF nên đạt mục tiêu hiện có
(20 PDF, 100 QA); đây là mục tiêu thu thập, không phải số lượng đã được chấm.
Đặt source-type đúng nhóm tài liệu; không gán mọi PDF thành born_digital.

Gói bổ sung:

- `qa_review.html`: biểu mẫu mở trực tiếp trên máy, không cần server hay mạng.
- `qa_review_bundle.json`: câu hỏi, PDF hash, nguồn trích xuất có trang, evidence,
  prediction và snapshot điểm retrieval trước ngưỡng nếu run có dữ liệu mới.
- `export_metadata.json`: số câu QA, số câu đủ snapshot để hiệu chỉnh và record
  bị bỏ do thiếu/stale/corrupt context.

File manifest/hàng đợi cũ vẫn được xuất cho các loại học liệu khác. Gói QA không
chứa binary PDF; cung cấp PDF gốc qua kênh riêng cho người chấm, đối chiếu SHA-256.
Nguồn trích xuất có thể bỏ sót hình/bảng/OCR, nên cần đọc PDF trước khi kết luận
tài liệu không có bằng chứng. Chỉ 32 source chunks tối đa của luồng QA preview
hiện tại được chấp nhận; không âm thầm cắt một tài liệu dài hơn để chấm.

Run cũ vẫn có thể được chấm nếu còn câu hỏi/nguồn hiện tại hợp lệ. Run thiếu
snapshot đầy đủ có `retrieval=null` và không được dùng để hiệu chỉnh. Công cụ
không lấy các đoạn đã vượt ngưỡng làm đại diện cho toàn bộ ứng viên.

## 2. Người chấm hoàn thiện nhãn

Mở `qa_review.html` bằng trình duyệt. Nhập mã người chấm và lần lượt:

1. Đọc câu hỏi, nguồn trích xuất và PDF gốc. Đánh dấu có/không cho từng đoạn,
   khả năng trả lời, tự viết đáp án chuẩn hoặc lý do không thể trả lời.
2. Xác nhận đã kiểm tra nguồn, khóa phần này để xem câu trả lời AI.
3. Chấm đúng/sai và sáu tiêu chí 1–5: độ đúng, bám nguồn, đủ ý, rõ ràng, hữu ích
   cho học tập, không lặp. Đếm phát biểu thực tế và phát biểu không được nguồn hỗ trợ.
4. Lưu từng câu rồi **Tải JSON các câu đã chấm**; đặt file `qa-annotations.json`
   bên cạnh bundle. Trang giữ nhãn trong bộ nhớ, không tự lưu vào ổ đĩa/browser storage.

Nhãn nguồn cần chỉ ra **mọi đoạn liên quan trong nguồn**, kể cả đoạn retrieval
không tìm được. Nhờ đó nguồn bị bỏ sót vẫn được tính false negative. Nếu hệ thống
từ chối trả lời khi tài liệu có bằng chứng, đánh dấu kết quả sai. Với abstention,
số phát biểu thực tế và không được hỗ trợ phải bằng 0. Với câu trả lời có claims,
không được bỏ các claims để làm mất mẫu số unsupported-claim rate.

Mỗi nhãn gắn với hash toàn gói câu hỏi: thay câu hỏi, nguồn, điểm retrieval,
prediction hay PDF sẽ làm công cụ từ chối nhãn cũ. Mã người chấm/timestamp là
tự xác nhận của người chấm, không phải chữ ký xác thực. Cần đánh giá chéo giữa
người chấm nếu dùng kết quả để quyết định phát hành.

Xem tiến độ:

```powershell
python -m edumind_ai_core.v2.qa_evaluation status data/exports/qa-vi-001/qa_review_bundle.json --annotations data/exports/qa-vi-001/qa-annotations.json
```

## 3. Nhập nhãn vào manifest và lưu gold có hash

```powershell
python -m edumind_ai_core.v2.qa_evaluation import-reviews data/exports/qa-vi-001/qa_review_bundle.json data/exports/qa-vi-001/qa-annotations.json data/exports/qa-vi-001/manifest.json data/exports/qa-vi-001-reviewed
```

Công cụ đối chiếu packet/prediction/source/split, tạo file gold có SHA-256 và
manifest mới cùng báo cáo rubric hiện có. Dùng manifest draft ban đầu; chọn thư
mục mới cho mỗi lần nhập, giữ nguyên các đợt chấm trước. Có thể nhập một phần;
những case còn lại vẫn draft và không được tính như đã chấm. Lệnh evaluation
hiện có tiếp tục kiểm tra các gold file bằng `verify_gold_references`.

## 4. Hiệu chỉnh chỉ trên development

```powershell
python -m edumind_ai_core.v2.qa_evaluation calibrate data/exports/qa-vi-001/qa_review_bundle.json data/exports/qa-vi-001/qa-annotations.json data/exports/qa-vi-001-cutoff
```

Tất cả case tiếng Việt trong development cần nhãn hoàn chỉnh, nguồn đã xác minh
và điểm **toàn bộ** ứng viên trước cutoff. Development cần có cả câu có và không
có đáp án. Công cụ từ chối câu hỏi/PDF trùng lặp và nhiều cấu hình retrieval/model
trong cùng phép hiệu chỉnh. Chọn các job cùng cấu hình để xuất nếu gặp lỗi này.
Ứng viên đã chấm phải có cả nguồn liên quan và không liên quan; nếu retrieval bỏ
sót toàn bộ gold, cần sửa retrieval trước, không tạo ngưỡng đề xuất vô nghĩa.

Lưới cố định 0 đến 1, bước 0,05; tối ưu micro F1 của bộ lọc điểm nguồn. Khi hòa,
chọn ngưỡng cao hơn. Quy tắc giữ nguồn là `rerank_score >= cutoff`, giống runtime.
File `policy.json` lưu ngưỡng, revision/fingerprint retrieval, hash dữ liệu và nhãn
development, PDF hash đã dùng, `production_approved=false`. File `results.json`
giữ toàn bộ lưới và mẫu số TP/FP/FN để kiểm tra. Thay nhãn test không thay policy.

Đây là hiệu chỉnh **bộ lọc ứng viên**, trước top-k, đa dạng chương và token budget.
Không gọi kết quả đó là recall@4 hay độ đúng QA. Điểm sigmoid chưa phải xác suất
đã hiệu chuẩn. Không tự thay `AI_V2_QA_MIN_RELEVANCE` từ một mẫu nhỏ.

## 5. Kiểm tra test với policy đã đóng băng

```powershell
python -m edumind_ai_core.v2.qa_evaluation evaluate data/exports/qa-vi-001/qa_review_bundle.json data/exports/qa-vi-001/qa-annotations.json data/exports/qa-vi-001-cutoff/policy.json data/exports/qa-vi-001-test
```

Test cần nhãn đầy đủ, cùng cấu hình retrieval và PDF khác development đã đóng
băng. Cùng PDF hash luôn thuộc cùng split từ lúc export; vẫn cần kiểm tra PDF
gần trùng về nội dung. Test được đánh giá ở ngưỡng cố định, không chọn lại ngưỡng.

Báo cáo tách metric của bộ lọc nguồn và độ đúng **câu trả lời đã lưu ở ngưỡng cũ**.
Nó không chứng minh chất lượng câu trả lời nếu chạy lại ở ngưỡng đề xuất. Trước
khi đổi runtime cần xem xét mẫu số, độ phủ loại PDF, chất lượng nhãn và kiểm thử
end-to-end; một lần sinh lại sau thay đổi cần consent và ngân sách riêng.

Hiện chưa có nhãn thật được tạo tự động. Khi thiếu nhãn, báo cáo ghi chưa đo và
lệnh hiệu chỉnh từ chối; dữ liệu tổng hợp trong tests không được tính vào gold.
Tham khảo [QA preview](QA_V2_PREVIEW.md) và [đo lường AI](AI_MEASUREMENT_AND_REVIEW.md).
