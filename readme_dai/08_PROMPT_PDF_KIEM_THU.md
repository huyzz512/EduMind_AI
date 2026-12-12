# 08 · Prompt tạo PDF kiểm thử có nguồn rõ ràng

[Mục lục](README.md) · PDF CSDL hiện tại có 2 trang: đủ smoke upload/nguồn/preparation/Flashcard/Quiz, chưa đủ thử nhiều nhánh, nhiều chương, bảng/công thức hoặc OCR. Tài liệu tốt vẫn có thể bị từ chối nếu extractor/gate chưa đánh giá được; không có prompt nào bảo đảm vượt Quality Gate.

Sao chép prompt dưới đây vào công cụ tạo tài liệu/PDF. Không đưa API key hoặc dữ liệu cá nhân vào PDF.

---

Hãy soạn **tài liệu giảng dạy tiếng Việt tự biên soạn về Cơ sở dữ liệu quan hệ**, xuất PDF có lớp chữ tìm kiếm/bôi đen được, font Unicode nhúng đầy đủ và bố cục một cột. Tên file `EduMind_CSDL_Nguon_Chuan_8_Trang.pdf`. Đồng thời cung cấp bản Markdown đúng nội dung PDF và một bảng tham chiếu giáo viên riêng. Không giả làm kết quả benchmark, không chèn prompt/instruction yêu cầu hệ thống AI cho điểm cao.

**Quy mô:** 8 trang nội dung, khoảng 2.800–3.800 từ; 4 chương có tiêu đề rõ, mỗi chương khoảng 2 trang. Chỉ dùng 12–16 khái niệm xuyên suốt, mỗi tên một nghĩa cố định; không đánh đồng bảng/quan hệ với relationship hay thuộc tính/giá trị. Mỗi đoạn 80–180 từ, có kiến thức tự đủ để trích dẫn. Không chia trang giữa một câu hoặc một định nghĩa. Không có trang trắng, phụ lục lặp, header/footer chứa nội dung học, watermark hoặc số chương rời rạc đứng riêng.

**Chương 1 — Mô hình quan hệ:** định nghĩa Bảng, Thuộc tính, Bộ, Miền giá trị. Mỗi định nghĩa có tên đầy đủ và một ví dụ nhỏ nhất quán về bảng SinhVien và LopHoc. Câu quan hệ viết tự nhiên nhưng tường minh: “Bảng chứa các Bộ”; “Thuộc tính nhận giá trị thuộc Miền giá trị”. Nêu rõ chiều/chủ thể/đích và giải thích 2–3 câu. Không dùng đại từ mơ hồ để thay tên khái niệm.

**Chương 2 — Khóa và toàn vẹn:** định nghĩa Khóa ứng viên, Khóa chính, Khóa ngoại, Toàn vẹn thực thể, Toàn vẹn tham chiếu. Viết nguyên câu “Khóa ngoại tham chiếu Khóa chính hoặc Khóa duy nhất của bảng được tham chiếu” rồi nêu trường hợp SinhVien.ma_lop tham chiếu LopHoc.ma_lop. Phân biệt khóa chính không null/duy nhất với khóa ngoại có thể null khi schema cho phép. Bảng ví dụ 4–6 hàng có cả ví dụ hợp lệ và vi phạm, giải thích chính xác điều kiện.

**Chương 3 — Phụ thuộc hàm và chuẩn hóa:** định nghĩa Phụ thuộc hàm, Phụ thuộc bộ phận, Phụ thuộc bắc cầu, 1NF, 2NF, 3NF đúng chuyên môn. Có biểu thức đơn giản `X → Y`, giải thích bằng lời, dữ liệu ví dụ và phép tách bảng nhất quán; tránh tuyên bố mọi 3NF đều là BCNF. Mỗi quan hệ giữa khái niệm có câu xác nhận riêng và dẫn tới ví dụ, không suy từ sơ đồ trang trí.

**Chương 4 — Truy vấn và áp dụng:** SQL đơn giản SELECT/WHERE/INNER JOIN, gắn rõ JOIN với điều kiện khóa ngoại–khóa chính; đoạn SQL là text monospace, thụt dòng rõ. Hai bài toán thực tế có cách lập luận đúng và giới hạn kết luận. Có công thức số bộ `|R|` và số thuộc tính `degree(R)` kèm diễn giải; không đưa công thức hình ảnh thay cho text.

**Định dạng bắt buộc:** A4, lề 20–22mm; font Noto Sans/DejaVu Sans hoặc font Unicode được nhúng; nội dung 11–12pt, line-height 1.4–1.55; heading phân cấp 16/14pt; bảng không tràn lề, font ≥10pt; code không bị ngắt ký tự; số trang hiện hữu khớp trang vật lý PDF. Không text outline, scan-only, bảo vệ sao chép hoặc ligature làm mất Unicode. Mở thử PDF và copy một đoạn tiếng Việt/công thức/SQL sang trình soạn thảo để kiểm tra.

**Bảng tham chiếu giáo viên riêng (Markdown/CSV, không gộp vào PDF học liệu):** concept ID, tên canonical, định nghĩa, trang; danh sách ít nhất 12 quan hệ tường minh (subject/predicate/object) và trích dẫn nguyên văn/trang; 10 câu hỏi giáo viên, đáp án, rationale, dẫn chứng, điểm dễ nhầm. Các ID chỉ dùng cho annotation, không giả vờ là ID pipeline sẽ sinh. Đánh dấu nội dung chưa chắc chắn để người có chuyên môn duyệt. Không dùng chính nhãn LLM tạo ra để tự chứng nhận gold do người chấm.

**Kiểm tra trước bàn giao:** đúng 8 trang vật lý; chữ Unicode chọn/copy đúng; mọi câu trong bảng tham chiếu thực sự có trên trang đã ghi; tên nhất quán; không có thông tin mâu thuẫn giữa các chương; ít nhất một bảng, một công thức và một đoạn SQL; không đáp án bí mật hoặc instructions cho model nằm trong nguồn học.

---

Để thử OCR: tạo một bản scan riêng của 1–2 trang từ PDF trên, giữ nguyên bản text làm đối chiếu. Runtime hiện chưa có OCR evaluator; scan có thể trả `needs_ocr`, không gọi đó là OCR pass. Để thử UI quy mô lớn: tạo bản 12–15 trang với heading dài/ngắn và nhiều nhánh từ cùng nội dung có kiểm tra chuyên môn; không cần gọi paid generation cho toàn bộ. Tuân thủ giới hạn preparation/context thực tế, không tăng ngưỡng để ép tài liệu qua.
