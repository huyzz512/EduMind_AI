"use client";

import { ChangeEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiError, api } from "@/lib/api";
import { AuthGuard } from "@/components/auth-guard";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";
import { StatusBadge } from "@/components/status-badge";
import { UiIcon } from "@/components/ui-icon";
import type { DocumentItem } from "@/lib/types";

const MAX_CLIENT_FILE_BYTES = 15 * 1024 * 1024;

function DocumentsContent() {
  const router = useRouter();
  const { token, user, signOut } = useAuth();
  const fileInput = useRef<HTMLInputElement | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [search, setSearch] = useState("");
  useEffect(() => { setSearch(new URLSearchParams(window.location.search).get("search") ?? ""); }, []);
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
  const completed = documents.filter((d) => ["processed", "completed"].includes(d.status)).length;
  const unfinished = documents.filter((d) => ["uploaded", "queued", "processing"].includes(d.status)).length;

  return (
    <div className="space-y-7">
      <section className="relative overflow-hidden rounded-[28px] border border-violet-100 bg-gradient-to-r from-violet-50 via-white to-sky-50/50 p-6 sm:p-9">
        <div className="flex flex-wrap items-center justify-between gap-5"><div><p className="section-eyebrow">Không gian học tập của bạn</p><h1 className="mt-2 text-3xl font-bold tracking-tight text-navy sm:text-4xl">Thư viện tài liệu</h1><p className="mt-3 text-sm leading-7 text-slate-600">{user?.full_name ? `Chào ${user.full_name}! ` : ""}Quản lý những tài liệu cần học, ngay trong một nơi.</p></div>
          <div><input aria-label="Chọn PDF để tải lên" ref={fileInput} type="file" accept="application/pdf,.pdf" className="hidden" onChange={upload} disabled={uploading}/><button type="button" className="btn-primary" onClick={()=>fileInput.current?.click()} disabled={uploading}><UiIcon name="upload" size={19}/>{uploading ? "Đang tải tài liệu..." : "Tải tài liệu PDF"}</button></div>
        </div>
      </section>
      <section className="grid gap-4 sm:grid-cols-3" aria-label="Thống kê tài liệu">
        {[
          {icon:"book" as const, label:"Tổng tài liệu", value:documents.length, tone:"bg-sky-50 text-sky-700"},
          {icon:"check" as const, label:"Sẵn sàng học", value:completed, tone:"bg-violet-50 text-violet-700"},
          {icon:"clock" as const, label:"Đang xử lý", value:unfinished, tone:"bg-amber-50 text-amber-700"},
        ].map(card=><article key={card.label} className="panel flex items-center gap-4"><span className={`grid h-14 w-14 shrink-0 place-items-center rounded-2xl ${card.tone}`}><UiIcon name={card.icon} size={25}/></span><div><p className="text-sm font-medium text-slate-500">{card.label}</p><p className="mt-1 text-3xl font-bold text-navy">{card.value}</p></div></article>)}
      </section>
      <ErrorMessage message={error}/>
      <section className="panel space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4"><div><h2 className="section-title">Tài liệu của tôi</h2><p className="mt-1 text-sm text-slate-500">Chọn một tài liệu để đọc, ôn tập hoặc làm Quiz.</p></div><button type="button" className="btn-secondary text-sm" onClick={()=>{setLoading(true);void refresh();}} disabled={loading}><UiIcon name="refresh" size={17}/> Làm mới</button></div>
        <div className="relative"><label className="sr-only" htmlFor="document-search">Tìm kiếm tài liệu</label><UiIcon name="search" size={19} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"/><input id="document-search" className="input-field pl-12" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Tìm theo tên tài liệu..." /></div>
        {loading ? <div role="status" className="empty-state">Đang tải thư viện của bạn...</div> : filtered.length===0 ? <div className="empty-state"><span className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-violet-50 text-violet-600"><UiIcon name={search?"search":"upload"} size={32}/></span><p className="mt-4 text-lg font-bold text-navy">{search?"Chưa tìm thấy tài liệu":"Thư viện đang trống"}</p><p className="mt-2 text-sm text-slate-500">{search?"Thử tìm bằng từ khóa khác nhé.":"Tải PDF đầu tiên để bắt đầu xây dựng kho kiến thức."}</p>{!search && <button className="btn-primary mt-5" onClick={()=>fileInput.current?.click()} type="button" disabled={uploading}>Tải PDF đầu tiên <UiIcon name="arrow-right" size={17}/></button>}</div> :
          <div className="grid gap-3 sm:grid-cols-2">{filtered.map(document=><Link key={document.id} href={`/documents/${encodeURIComponent(document.id)}`} className="group flex items-start gap-4 rounded-[20px] border border-slate-200 bg-white p-4 transition duration-200 hover:-translate-y-0.5 hover:border-violet-200 hover:bg-violet-50/30 hover:shadow-md"><span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-rose-50 text-rose-600"><UiIcon name="file" size={27}/></span><div className="min-w-0 flex-1"><h3 className="break-words text-sm font-bold leading-6 text-navy">{document.original_filename}</h3><div className="mt-2 flex flex-wrap items-center gap-2"><span className="text-xs text-slate-500">{document.page_count ?? "—"} trang</span><StatusBadge status={document.status}/></div></div><UiIcon name="chevron-right" size={19} className="mt-3 shrink-0 text-slate-300 transition group-hover:translate-x-1 group-hover:text-violet-600"/></Link>)}</div>}
      </section>
    </div>
  );
}

export default function DocumentsPage() {
  return <AuthGuard><DocumentsContent/></AuthGuard>;
}
