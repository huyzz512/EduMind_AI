/** Translate stable backend error codes without revealing upstream responses. */
export function aiServiceErrorMessage(detail: unknown): string | null {
  if (typeof detail !== "string") return null;
  const code = /AI processing failed: ([a-z0-9_]+)/.exec(detail)?.[1];
  const messages: Record<string, string> = {
    provider_authentication: "Gemini từ chối xác thực. Cần kiểm tra khóa truy cập AI của hệ thống.",
    provider_permission_denied: "Tài khoản AI chưa được cấp quyền truy cập dịch vụ hoặc model này.",
    provider_model_not_found: "Model Gemini đã cấu hình không khả dụng cho tài khoản này.",
    provider_rate_limited: "Gemini đã chạm giới hạn lượt gọi hoặc quota. Vui lòng chờ rồi thử lại.",
    provider_billing: "Tài khoản dịch vụ AI cần được kiểm tra hạn mức hoặc thanh toán.",
    provider_timeout: "Gemini phản hồi quá chậm. Vui lòng thử lại sau.",
    provider_network_error: "Backend chưa kết nối được tới Gemini. Vui lòng kiểm tra kết nối rồi thử lại.",
    provider_unavailable: "Gemini đang tạm thời không khả dụng. Vui lòng thử lại sau.",
    provider_bad_request: "Gemini không chấp nhận cấu hình yêu cầu hiện tại. Cần kiểm tra model và tham số AI.",
    provider_incomplete: "Gemini trả kết quả chưa hoàn chỉnh. Vui lòng thử lại.",
  };
  if (code && messages[code]) return messages[code];
  if (/BGE-M3 model is not available|Local BGE model path and pinned revision required/.test(detail)) {
    return "Mô hình embedding BGE-M3 chưa sẵn sàng. Cần kiểm tra mô hình trên hệ thống.";
  }
  if (detail.includes("Gemini API key is not configured")) return "Hệ thống chưa được cấu hình khóa truy cập Gemini.";
  if (detail.includes("LLM disabled: configure LLM_MODE")) return "Chức năng AI chưa được bật trên hệ thống.";
  if (detail.includes("Embedding disabled: configure EMBEDDING_MODE")) return "Chức năng lập chỉ mục AI chưa được bật trên hệ thống.";
  if (detail.includes("Unable to persist learning artifact")) return "Không lưu được học liệu vào cơ sở dữ liệu. Vui lòng thử lại sau.";
  return null;
}
