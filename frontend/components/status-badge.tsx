import { quizStatusLabel } from "@/lib/vi-labels";
const details: Record<string, { text: string; css: string }> = {
  queued: { text: "Đang chờ", css: "bg-warning-soft text-warning ring-warning/40" },
  uploaded: { text: "Đã tải lên", css: "bg-info-soft text-info ring-info/40" },
  running: { text: "Đang xử lý", css: "bg-info-soft text-info ring-info/40" },
  processed: { text: "Sẵn sàng học", css: "bg-success-soft text-success ring-success/40" },
  processing: { text: "Đang xử lý", css: "bg-info-soft text-info ring-info/40" },
  completed: { text: "Hoàn thành", css: "bg-success-soft text-success ring-success/40" },
  needs_ocr: { text: "Cần OCR", css: "bg-warning-soft text-warning ring-warning/40" },
  failed: { text: "Thất bại", css: "bg-danger-soft text-danger ring-danger/40" },
};

export function StatusBadge({ status }: { status: string }) {
  const item = details[status] ?? { text: quizStatusLabel(status), css: "bg-surface-2 text-fg ring-line" };
  const active = ["queued", "running", "processing"].includes(status);
  return <span className={`edm-status inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ring-1 ${item.css}`}>
    {active && <span className="edm-status-dot" aria-hidden="true"/>}{item.text}
  </span>;
}
