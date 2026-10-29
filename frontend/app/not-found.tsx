import Link from "next/link";

export default function NotFound() {
  return <section className="mx-auto max-w-xl rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-slate-700 dark:bg-slate-900">
    <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Không tìm thấy trang</h1>
    <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">Đường dẫn có thể sai hoặc nội dung không còn được truy cập.</p>
    <Link href="/documents" className="btn-primary mt-5 inline-flex">Về thư viện tài liệu</Link>
  </section>;
}
