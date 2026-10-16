const details: Record<string, { text: string; css: string }> = {
  queued: { text: "Đang chờ", css: "bg-amber-50 text-amber-800 ring-amber-200" },
  uploaded: { text: "Đã tải lên", css: "bg-sky-50 text-sky-800 ring-sky-200" },
  running: { text: "Đang xử lý", css: "bg-sky-50 text-sky-800 ring-sky-200" },
  completed: { text: "Hoàn thành", css: "bg-emerald-50 text-emerald-800 ring-emerald-200" },
  needs_ocr: { text: "Cần OCR", css: "bg-orange-50 text-orange-800 ring-orange-200" },
  failed: { text: "Thất bại", css: "bg-rose-50 text-rose-800 ring-rose-200" },
};

export function StatusBadge({ status }: { status: string }) {
  const item = details[status] ?? { text: status, css: "bg-slate-100 text-slate-700 ring-slate-200" };
  return <span className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ring-1 ${item.css}`}>{item.text}</span>;
}
