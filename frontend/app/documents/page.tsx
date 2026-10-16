"use client";

import { ChangeEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import { AuthGuard } from "@/components/auth-guard";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";
import { StatusBadge } from "@/components/status-badge";
import type { DocumentItem } from "@/lib/types";

const MAX_CLIENT_FILE_BYTES = 15 * 1024 * 1024;

function DocumentsContent() {
  const router = useRouter();
  const { token, user, signOut } = useAuth();
  const fileInput = useRef<HTMLInputElement | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    if (!token) return;
    setError(null);
    try {
      const items = await api.listDocuments(token, signal);
      setDocuments(items);
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setError(err instanceof Error ? err.message : "Không thể lấy danh sách tài liệu.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [token, signOut]);

  useEffect(() => {
    const abort = new AbortController();
    void refresh(abort.signal);
    return () => abort.abort();
  }, [refresh]);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !token) return;
    event.target.value = ""; // Cho phep tai lai cung mot file neu muon.
    setError(null);
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Vui lòng chọn tệp có đuôi .pdf."); return;
    }
    if (file.size === 0 || file.size > MAX_CLIENT_FILE_BYTES) {
      setError("File phải lớn hơn 0 và không quá 15 MiB."); return;
    }

    setUploading(true);
    try {
      const result = await api.uploadPdf(token, file);
      // Dua ca 2 ID tren URL de trang chi tiet kiem tra duoc Processing Job.
      const query = new URLSearchParams({ job: result.job_id });
      router.push(`/documents/${encodeURIComponent(result.document_id)}?${query.toString()}`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setError(err instanceof Error ? err.message : "Upload không thành công.");
    } finally { setUploading(false); }
  }

  const filtered = useMemo(
    () => documents.filter((doc) => doc.original_filename.toLocaleLowerCase("vi").includes(search.toLocaleLowerCase("vi"))),
    [documents, search],
  );
  const completed = documents.filter((d) => d.status === "completed").length;
  const unfinished = documents.filter((d) => ["uploaded", "queued", "running"].includes(d.status)).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><p className="mb-2 text-sm font-semibold text-teal-700">Không gian học tập</p>
          <h1 className="text-3xl font-extrabold text-navy sm:text-4xl">Thư viện tài liệu</h1>
          <p className="mt-2 text-slate-600">Xin chào {user?.full_name}. Tài liệu của bạn được quản lý riêng tư.</p>
        </div>
        <div>
          <input aria-label="Chọn PDF để tải lên" ref={fileInput} type="file" accept="application/pdf,.pdf" className="hidden" onChange={upload} disabled={uploading}/>
          <button type="button" className="btn-primary" onClick={() => fileInput.current?.click()} disabled={uploading}>
            {uploading ? "Đang tải PDF..." : "+ Tải PDF lên"}
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="panel"><p className="text-sm text-slate-500">Tổng tài liệu</p><p className="mt-2 text-3xl font-extrabold text-navy">{documents.length}</p></div>
        <div className="panel"><p className="text-sm text-slate-500">Đã xử lý</p><p className="mt-2 text-3xl font-extrabold text-emerald-700">{completed}</p></div>
        <div className="panel"><p className="text-sm text-slate-500">Đang chờ / xử lý</p><p className="mt-2 text-3xl font-extrabold text-sky-700">{unfinished}</p></div>
      </div>

      <ErrorMessage message={error} />
      <section className="panel space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><h2 className="text-xl font-bold text-navy">Tài liệu đã tải</h2><p className="text-sm text-slate-500">Chọn tài liệu để xem trang và đoạn kiến thức.</p></div>
          <button className="btn-secondary text-sm" onClick={() => { setLoading(true); void refresh(); }} disabled={loading}>Làm mới</button>
        </div>
        <label className="sr-only" htmlFor="document-search">Tìm kiếm tài liệu</label>
        <input id="document-search" className="input-field" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Tìm theo tên PDF..." />
        {loading ? <p role="status" className="py-8 text-center text-sm text-slate-500">Đang tải dữ liệu...</p>
          : filtered.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-4 py-12 text-center">
              <p className="text-lg font-semibold text-slate-700">{search ? "Không tìm thấy tài liệu" : "Chưa có tài liệu"}</p>
              <p className="mt-1 text-sm text-slate-500">{search ? "Hãy thử từ khóa khác." : "Nhấn Tải PDF lên để bắt đầu."}</p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {filtered.map((document) => (
                <Link key={document.id} href={`/documents/${encodeURIComponent(document.id)}`} className="flex flex-wrap items-center justify-between gap-3 rounded-xl px-2 py-4 transition hover:bg-slate-50 sm:px-4">
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-rose-50 text-xl text-rose-700" aria-hidden="true">PDF</span>
                    <div className="min-w-0"><h3 className="break-all font-semibold text-navy">{document.original_filename}</h3>
                      <p className="text-xs text-slate-500">{document.page_count ?? "Chưa rõ"} trang</p></div>
                  </div>
                  <div className="flex items-center gap-3"><StatusBadge status={document.status}/><span aria-hidden="true" className="text-xl text-slate-400">→</span></div>
                </Link>
              ))}
            </div>
          )}
      </section>
      <p className="text-xs text-slate-500">Giới hạn mẫu: PDF tối đa 15 MiB. File scan có thể cần OCR; chức năng OCR chưa có ở Bước 6.</p>
    </div>
  );
}

export default function DocumentsPage() {
  return <AuthGuard><DocumentsContent/></AuthGuard>;
}
