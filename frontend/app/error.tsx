"use client";

import { useEffect } from "react";

export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    // React error boundary will capture client rendering errors. Avoid logging tokens or document text.
    if (process.env.NODE_ENV === "development") console.error("EduMind rendering error", error.name);
  }, [error]);
  return <section role="alert" className="mx-auto max-w-xl rounded-2xl border border-rose-200 bg-white p-6 text-center dark:border-rose-900 dark:bg-slate-900">
    <h1 className="text-xl font-bold text-slate-900 dark:text-white">Có lỗi khi hiển thị trang</h1>
    <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">Dữ liệu học tập của bạn vẫn được quản lý ở máy chủ. Bạn có thể thử tải lại giao diện.</p>
    <button type="button" className="btn-primary mt-5" onClick={() => reset()}>Thử lại</button>
  </section>;
}
