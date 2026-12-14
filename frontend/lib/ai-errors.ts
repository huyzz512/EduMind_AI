/** Translate stable backend error codes without revealing upstream responses. */
export function aiServiceErrorCode(detail: unknown): string | null {
  const structuredCode = detail && typeof detail === "object" && "code" in detail && typeof detail.code === "string" ? detail.code : null;
  const text = typeof detail === "string" ? detail : "";
  const code = structuredCode ?? /^AI processing failed: ([a-z0-9_]+)(?:\s|$)/.exec(text)?.[1]
    ?? (/^[a-z][a-z0-9_]+$/.test(text) ? text : null);
  return code && /^[a-z][a-z0-9_]+$/.test(code) ? code : null;
}

export function aiServiceErrorMessage(detail: unknown): string | null {
  const code = aiServiceErrorCode(detail);
  const text = typeof detail === "string" ? detail : "";
  const messages: Record<string, string> = {
    mcq_no_answerable_objective: "Đoạn nguồn vừa chọn chỉ có tiêu đề hoặc bài tập chưa có lời giải, chưa đủ dữ kiện để tạo câu hỏi có đáp án kiểm chứng được. Hãy chọn phần kiến thức khác trong PDF.",
    flashcard_answer_repeats_question: "Thẻ vừa tạo có đáp án lặp lại câu hỏi hoặc chỉ nhắc lại tiêu đề nên chưa được đưa vào bộ học. Hãy tạo lại để chọn kiến thức khác có câu trả lời trong PDF.",
    provider_authentication: "OpenAI từ chối xác thực. Cần kiểm tra khóa truy cập AI của hệ thống.",
    provider_permission_denied: "Tài khoản AI chưa được cấp quyền truy cập dịch vụ hoặc model này.",
    provider_model_not_found: "Model OpenAI đã cấu hình không khả dụng cho tài khoản này.",
    provider_rate_limited: "OpenAI đang giới hạn tốc độ lượt gọi hoặc token. Hãy chờ rồi thử lại, hoặc kiểm tra rate limit của organization/project.",
    provider_insufficient_quota: "Organization/project OpenAI đã hết credit hoặc chạm giới hạn sử dụng/chi tiêu. Hãy kiểm tra Billing và Limits của đúng project chứa API key.",
    provider_billing: "Tài khoản dịch vụ AI cần được kiểm tra hạn mức hoặc thanh toán.",
    provider_timeout: "OpenAI phản hồi quá chậm. Vui lòng thử lại sau.",
    provider_network_error: "Backend chưa kết nối được tới OpenAI. Vui lòng kiểm tra kết nối rồi thử lại.",
    provider_unavailable: "OpenAI đang tạm thời không khả dụng. Vui lòng thử lại sau.",
    provider_bad_request: "OpenAI không chấp nhận cấu hình yêu cầu hiện tại. Cần kiểm tra model và tham số AI.",
    provider_incomplete: "OpenAI trả kết quả chưa hoàn chỉnh. Vui lòng thử lại.",
    permission_not_verified: "Chưa xác nhận quyền sử dụng tài liệu. Hãy kiểm tra quyền và xác nhận trước khi xử lý.",
    external_processing_not_authorized: "Chưa có sự đồng ý gửi đoạn nguồn tới dịch vụ AI. Hãy xác nhận rồi thử lại.",
    empty_input: "PDF không có dữ liệu. Hãy chọn lại tệp có nội dung.",
    invalid_pdf: "Tệp PDF không hợp lệ. Hãy kiểm tra và tải lại tệp.",
    invalid_pdf_signature: "Tệp không có định dạng PDF hợp lệ. Hãy chọn lại tệp.",
    encrypted_pdf: "PDF đang được bảo vệ bằng mật khẩu. Hãy tải bản đã mở khóa.",
    too_large: "PDF vượt giới hạn dung lượng cho phép. Hãy chia nhỏ tài liệu.",
    document_too_large: "PDF vượt giới hạn dung lượng cho phép. Hãy chia nhỏ tài liệu.",
    page_limit: "PDF vượt giới hạn số trang. Hãy chia nhỏ tài liệu.",
    ocr_unavailable: "PDF cần nhận dạng chữ từ ảnh; hệ thống hiện chưa có OCR phù hợp.",
    needs_ocr: "PDF chứa trang ảnh cần nhận dạng chữ. Hãy dùng bản PDF có văn bản để tạo học liệu.",
    io_error: "Không đọc được tệp nguồn. Hãy kiểm tra tài liệu và thử lại.",
    dependency_unavailable: "Thành phần xử lý PDF chưa sẵn sàng. Vui lòng thử lại sau.",
    hash_mismatch: "Tệp nguồn đã thay đổi. Hãy tải lại tài liệu trước khi xử lý.",
    document_hash_mismatch: "Tệp nguồn không khớp bản đã tải lên. Hãy tải lại tài liệu.",
    document_revision_changed: "Tài liệu đã thay đổi. Hãy làm mới và chuẩn bị lại tri thức.",
    document_not_found: "Không tìm thấy tài liệu hoặc bạn không còn quyền truy cập.",
    document_file_missing: "Không tìm thấy PDF trong kho lưu trữ. Hãy tải lại tài liệu.",
    document_not_ready: "PDF chưa xử lý xong. Hãy chờ hoàn tất trước khi tiếp tục.",
    document_not_ready_for_preparation: "PDF chưa sẵn sàng để trích xuất tri thức. Hãy kiểm tra trạng thái tài liệu.",
    no_source_chunks: "PDF chưa có đoạn văn bản sử dụng được. Hãy kiểm tra nội dung đã trích xuất.",
    source_chunk_limit_or_missing: "Nguồn văn bản bị thiếu hoặc vượt giới hạn xử lý. Hãy kiểm tra PDF và chuẩn bị lại tri thức.",
    preview_chunk_limit_exceeded: "PDF vượt giới hạn xử lý của AI Pipeline v2. Hãy dùng tài liệu ngắn hơn.",
    knowledge_preparation_required: "Cần trích xuất tri thức trước khi tạo học liệu. Hãy chạy bước chuẩn bị tri thức.",
    openai_not_configured: "Dịch vụ AI chưa được cấu hình. Cần kiểm tra khóa và model trên hệ thống.",
    preparation_not_enabled: "Tính năng trích xuất tri thức V2 chưa được bật.",
    generation_not_enabled: "Tính năng tạo học liệu V2 chưa được bật.",
    qa_not_ready: "Mô hình hỏi đáp chưa sẵn sàng. Hãy chờ worker kết nối rồi thử lại.",
    real_model_required: "Tính năng này cần model AI thật được cấu hình trên hệ thống.",
    invalid_preparation_output: "Tri thức AI trả về chưa khớp cấu trúc hoặc nguồn gốc yêu cầu. Cần kiểm tra model snapshot, phiên bản và chuẩn bị lại tri thức.",
    preparation_model_revision_mismatch: "Phiên bản model đã thay đổi. Hãy chuẩn bị lại tri thức trước khi tạo học liệu.",
    duplicate_claim_id: "AI tạo ra các tham chiếu nội dung bị trùng. Kết quả đã được chặn; cần kiểm tra bộ sinh học liệu trước khi tạo lại.",
    no_explicit_relations: "Tri thức đã trích xuất chưa có quan hệ giữa các khái niệm để tạo Mindmap. Hãy dùng tài liệu nêu rõ quan hệ và chuẩn bị lại tri thức.",
    model_revision_missing: "Hệ thống chưa cấu hình phiên bản model để xử lý tài liệu.",
    job_cancelled_or_lease_lost: "Công việc đã hủy hoặc worker mất quyền xử lý. Hãy làm mới trạng thái.",
    storage_temporarily_unavailable: "Kho dữ liệu tạm thời không phản hồi. Hãy chờ rồi thử lại.",
    worker_internal_error: "Worker gặp lỗi khi xử lý tài liệu. Hãy thử lại hoặc liên hệ quản trị viên.",
    attempts_exhausted: "Công việc đã hết lượt xử lý tự động. Hãy kiểm tra lỗi trước khi thử lại.",
    unauthorized_job_scope: "Bạn không có quyền xử lý nguồn tài liệu này.",
    invalid_option: "Lựa chọn không thuộc bài trắc nghiệm này. Hãy tải lại bài và chọn đáp án.",
    quiz_concept_mapping_unavailable: "Bài Quiz cũ chưa có ánh xạ khái niệm hợp lệ để cập nhật BKT. Hãy chuẩn bị tri thức và tạo bài Quiz V2 mới.",
    generation_claim_links_invalid: "Thẻ hoặc câu hỏi AI tạo chưa liên kết đầy đủ với các dẫn chứng nên chưa được công bố. Có thể thử tạo từng mục; hệ thống cần kiểm tra lại bộ sinh học liệu.",
    ai_contract_validation_failed: "Kết quả AI chưa đúng cấu trúc dữ liệu được kiểm định nên chưa thể sử dụng. Hãy thử lại với nhóm nhỏ hơn.",
    context_budget_exceeded: "Ngữ cảnh vượt giới hạn xử lý. Hãy dùng tài liệu ngắn hơn; nếu tạo theo lô, hãy giảm số câu hỏi hoặc thẻ mỗi lượt.",
    invalid_accepted_quality_report: "Kết quả chưa có báo cáo kiểm định hợp lệ nên chưa thể hiển thị. Hãy chuẩn bị lại tri thức.",
  };
  if (code && messages[code]) return messages[code];
  if (code) return "Không thể hoàn tất bước xử lý AI. Hãy làm mới trạng thái, kiểm tra nguồn PDF và thử lại nếu công việc cho phép.";
  if (/BGE-M3 model is not available|Local BGE model path and pinned revision required/.test(text)) {
    return "Mô hình embedding BGE-M3 chưa sẵn sàng. Cần kiểm tra mô hình trên hệ thống.";
  }
  if (text.includes("OpenAI API key is not configured")) return "Hệ thống chưa được cấu hình khóa truy cập OpenAI.";
  if (text.includes("LLM disabled: configure LLM_MODE")) return "Chức năng AI chưa được bật trên hệ thống.";
  if (text.includes("Embedding disabled: configure EMBEDDING_MODE")) return "Chức năng lập chỉ mục AI chưa được bật trên hệ thống.";
  if (text.includes("Unable to persist learning artifact")) return "Không lưu được học liệu vào cơ sở dữ liệu. Vui lòng thử lại sau.";
  return null;
}
