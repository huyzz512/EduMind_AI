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
import { SelectField } from "@/components/select-field";
import { documentMatchesStatus } from "@/lib/document-filters";
import type { DocumentItem } from "@/lib/types";

const MAX_CLIENT_FILE_BYTES = 15 * 1024 * 1024;

function DocumentsContent() {
  const router = useRouter();
  const { token, user, signOut } = useAuth();
  const fileInput = useRef<HTMLInputElement | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sortOrder, setSortOrder] = useState<"az" | "za">("az");
  const [page, setPage] = useState(1);
  const pageSize = 8;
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
    () => documents
      .filter(doc => doc.original_filename.toLocaleLowerCase("vi").includes(search.trim().toLocaleLowerCase("vi")))
      .filter(doc => documentMatchesStatus(doc.status,statusFilter))
      .sort((a, b) => (sortOrder === "az" ? 1 : -1) * a.original_filename.localeCompare(b.original_filename, "vi")),
    [documents, search, statusFilter, sortOrder],
  );
  useEffect(() => { setPage(1); }, [search, statusFilter, sortOrder]);
  const hasFilters = Boolean(search.trim()) || statusFilter !== "all";
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const visible = filtered.slice((Math.min(page, totalPages) - 1) * pageSize, Math.min(page, totalPages) * pageSize);
  const completed = documents.filter((d) => ["processed", "completed"].includes(d.status)).length;
  const unfinished = documents.filter((d) => ["uploaded", "queued", "processing"].includes(d.status)).length;

  return (
    <div className="space-y-7">
      <section className="rounded-[24px] border border-primary/20 bg-primary-soft p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-5"><div><p className="section-eyebrow">Không gian học tập của bạn</p><h1 className="mt-2 text-3xl font-bold tracking-tight text-fg sm:text-4xl">Thư viện tài liệu</h1><p className="mt-3 max-w-[65ch] text-sm leading-7 text-muted">{user?.full_name ? `Chào ${user.full_name}! ` : ""}Tải lên PDF, xem tiến trình xử lý, mở lại bài học và kiểm tra nguồn kiến thức.</p></div>
          <div><input aria-label="Chọn PDF để tải lên" ref={fileInput} type="file" accept="application/pdf,.pdf" className="hidden" onChange={upload} disabled={uploading}/><button type="button" className="btn-primary" onClick={()=>fileInput.current?.click()} disabled={uploading}><UiIcon name="upload" size={19}/>{uploading ? "Đang tải tài liệu..." : "Tải tài liệu PDF"}</button></div>
        </div>
      </section>
      <section className="grid gap-4 sm:grid-cols-3" aria-label="Thống kê tài liệu">
        {[
          {icon:"book" as const, label:"Tổng tài liệu", value:documents.length, tone:"bg-info-soft text-info"},
          {icon:"check" as const, label:"Sẵn sàng học", value:completed, tone:"bg-primary-soft text-primary"},
          {icon:"clock" as const, label:"Đang xử lý", value:unfinished, tone:"bg-warning-soft text-warning"},
        ].map(card=><article key={card.label} className="panel flex items-center gap-4"><span className={`grid h-14 w-14 shrink-0 place-items-center rounded-2xl ${card.tone}`}><UiIcon name={card.icon} size={25}/></span><div><p className="text-sm font-medium text-muted">{card.label}</p><p className="mt-1 text-3xl font-bold text-fg">{card.value}</p></div></article>)}
      </section>
      <ErrorMessage message={error}/>
      <section className="panel space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4"><div><h2 className="section-title">Tài liệu của tôi</h2><p className="mt-1 text-sm text-muted">Chọn một tài liệu để đọc, ôn tập hoặc làm Quiz.</p></div><button type="button" className="btn-secondary text-sm" onClick={()=>{setLoading(true);void refresh();}} disabled={loading}><UiIcon name="refresh" size={17}/> Làm mới</button></div>
        <div className="relative"><label className="sr-only" htmlFor="document-search">Tìm kiếm tài liệu</label><UiIcon name="search" size={19} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-muted"/><input id="document-search" className="input-field pl-12" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Tìm theo tên tài liệu..." /></div>
        <div className="grid gap-3 sm:grid-cols-2 sm:max-w-lg">
          <div><label htmlFor="document-status" className="edm-filter-label">Trạng thái</label>
            <SelectField id="document-status" label="Lọc tài liệu theo trạng thái" value={statusFilter} onChange={setStatusFilter}
              options={[{value:"all",label:"Tất cả trạng thái"},{value:"processed",label:"Đã xử lý"},
                {value:"processing",label:"Đang xử lý"},{value:"uploaded",label:"Mới tải lên"},
                {value:"needs_ocr",label:"Cần OCR"},{value:"failed",label:"Thất bại"}]}/></div>
          <div><label htmlFor="document-sort" className="edm-filter-label">Sắp xếp</label>
            <SelectField id="document-sort" label="Sắp xếp tài liệu" value={sortOrder}
              onChange={value=>setSortOrder(value as "az"|"za")}
              options={[{value:"az",label:"Tên A–Z"},{value:"za",label:"Tên Z–A"}]}/></div>
        </div>
        {loading ? <div role="status" aria-label="Đang tải danh sách tài liệu" className="grid gap-3 sm:grid-cols-2"><span className="sr-only">Đang tải thư viện của bạn...</span>{Array.from({length:4},(_,i)=><div key={i} className="edm-document-skeleton edm-skeleton"><span className="h-12 w-12 shrink-0 rounded-xl bg-surface-3"/><span className="min-w-0 flex-1 space-y-3"><span className="block h-4 w-4/5 rounded-full bg-surface-3"/><span className="block h-3 w-2/5 rounded-full bg-surface-3"/></span></div>)}</div> : filtered.length===0 ? <div className="empty-state"><span className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-primary-soft text-violet-600"><UiIcon name={search?"search":"upload"} size={32}/></span><p className="mt-4 text-lg font-bold text-fg">{hasFilters?"Không có tài liệu khớp bộ lọc":"Thư viện đang trống"}</p><p className="mt-2 text-sm text-muted">{hasFilters?"Thử đổi từ khóa hoặc đặt lại trạng thái để xem các tài liệu khác.":"Tải PDF đầu tiên để bắt đầu xây dựng kho kiến thức."}</p>{hasFilters && <button className="btn-secondary mt-5" type="button" onClick={()=>{setSearch("");setStatusFilter("all");}}>Đặt lại bộ lọc</button>}{!hasFilters && <button className="btn-primary mt-5" onClick={()=>fileInput.current?.click()} type="button" disabled={uploading}>Tải PDF đầu tiên <UiIcon name="arrow-right" size={17}/></button>}</div> :
          <div key={`${page}:${search}:${statusFilter}:${sortOrder}`} className="edm-stagger grid gap-3 sm:grid-cols-2">{visible.map(document=><Link key={document.id} href={`/documents/${encodeURIComponent(document.id)}`} className="edm-document-card group flex items-start gap-4"><span className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary"><UiIcon name="file" size={27}/></span><div className="min-w-0 flex-1"><h3 className="break-words text-sm font-bold leading-6 text-fg">{document.original_filename}</h3><div className="mt-2 flex flex-wrap items-center gap-2"><span className="text-xs text-muted">{document.page_count ?? "—"} trang</span><StatusBadge status={document.status}/></div></div><UiIcon name="chevron-right" size={19} className="mt-3 shrink-0 text-muted transition-transform group-hover:translate-x-1 group-hover:text-primary"/></Link>)}</div>}
        {totalPages > 1 && <nav aria-label="Phân trang tài liệu" className="flex items-center justify-center gap-3"><button type="button" className="btn-secondary text-xs" disabled={page <= 1} onClick={()=>setPage(p=>Math.max(1,p-1))}>Trang trước</button><span className="text-sm text-muted dark:text-slate-300">Trang {Math.min(page,totalPages)}/{totalPages}</span><button type="button" className="btn-secondary text-xs" disabled={page >= totalPages} onClick={()=>setPage(p=>Math.min(totalPages,p+1))}>Trang sau</button></nav>}
      </section>
    </div>
  );
}

export default function DocumentsPage() {
  return <AuthGuard><DocumentsContent/></AuthGuard>;
}
