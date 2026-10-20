import { quizStatusLabel } from "@/lib/vi-labels";
const details: Record<string, { text: string; css: string }> = {
  queued: { text: "Đang chờ", css: "bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-900/40 dark:text-amber-200 dark:ring-amber-700" },
  uploaded: { text: "Đã tải lên", css: "bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-900/40 dark:text-sky-200 dark:ring-sky-700" },
  running: { text: "Đang xử lý", css: "bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-900/40 dark:text-sky-200 dark:ring-sky-700" },
  processed: { text: "Sẵn sàng học", css: "bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-900/40 dark:text-emerald-200 dark:ring-emerald-700" },
  processing: { text: "Đang xử lý", css: "bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-900/40 dark:text-sky-200 dark:ring-sky-700" },
  completed: { text: "Hoàn thành", css: "bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-900/40 dark:text-emerald-200 dark:ring-emerald-700" },
  needs_ocr: { text: "Cần OCR", css: "bg-orange-50 text-orange-800 ring-orange-200 dark:bg-orange-900/40 dark:text-orange-200 dark:ring-orange-700" },
  failed: { text: "Thất bại", css: "bg-rose-50 text-rose-800 ring-rose-200 dark:bg-rose-900/40 dark:text-rose-200 dark:ring-rose-700" },
};

export function StatusBadge({ status }: { status: string }) {
  const item = details[status] ?? { text: quizStatusLabel(status), css: "bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:ring-slate-700" };
  return <span className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ring-1 ${item.css}`}>{item.text}</span>;
}
