"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { EvidenceButton } from "@/components/evidence-button";
import type { RetrievalSearchResponse } from "@/lib/types";

export function DocumentRetrieval({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token } = useAuth();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<RetrievalSearchResponse | null>(null);
  const [indexed, setIndexed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    setIndexed(false); setBusy(false); setResult(null); setError(null);
    return () => controller.current?.abort();
  }, [documentId, token]);

  const index = async () => {
    if (!token) return;
    controller.current?.abort(); const request = new AbortController(); controller.current = request;
    setBusy(true); setError(null);
    try { await api.indexDocument(token, documentId, request.signal); if (!request.signal.aborted) setIndexed(true); }
    catch (e) { if (!request.signal.aborted) setError(e instanceof Error ? e.message : "Không thể chuẩn bị dữ liệu tìm kiếm."); }
    finally { if (!request.signal.aborted) setBusy(false); }
  };

  const search = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!token || !query.trim()) return;
    controller.current?.abort(); const request = new AbortController(); controller.current = request;
    setBusy(true); setError(null); setResult(null);
    try { const response = await api.searchChunks(token, documentId, query.trim(), request.signal); if (!request.signal.aborted) setResult(response); }
    catch (e) { if (!request.signal.aborted) setError(e instanceof Error ? e.message : "Không tìm kiếm được."); }
    finally { if (!request.signal.aborted) setBusy(false); }
  };

  return <section className="panel space-y-6" id="search-document">
    <div className="flex flex-wrap items-start justify-between gap-4"><div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="search" size={23}/></span><div><p className="section-eyebrow">Khám phá tài liệu</p><h2 className="section-title mt-1">Tìm kiếm kiến thức</h2><p className="mt-1 text-sm text-muted">Tìm đoạn nội dung liên quan và xem vị trí trong tài liệu của bạn.</p></div></div>
      <button type="button" className="btn-secondary text-sm" onClick={() => void index()} disabled={!hasChunks || busy || !token}><UiIcon name={indexed ? "check" : "layers"} size={17}/>{indexed ? "Đã chuẩn bị" : "Chuẩn bị tìm kiếm"}</button>
    </div>
    <form onSubmit={e=>void search(e)} className="flex flex-col gap-3 rounded-[22px] border border-primary/20 bg-gradient-to-r from-violet-50/70 to-white p-3 sm:flex-row sm:items-center">
      <label htmlFor="retrieval-query" className="sr-only">Nội dung cần tìm</label><UiIcon name="search" className="ml-1 hidden shrink-0 text-primary sm:block" size={21}/>
      <input id="retrieval-query" className="input-field min-w-0 flex-1 border-transparent bg-surface" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ví dụ: Router hoạt động như thế nào?" required minLength={2} maxLength={1000}/>
      <button className="btn-primary shrink-0" type="submit" disabled={!token || busy || !hasChunks}>{busy ? "Đang tìm..." : <>Tìm trong tài liệu <UiIcon name="arrow-right" size={17}/></>}</button>
    </form>
    {!hasChunks && <p className="rounded-2xl border border-amber-100 bg-warning-soft px-4 py-3 text-sm text-warning">Hãy đợi tài liệu xử lý xong để bắt đầu tìm kiếm.</p>}
    {error && <p role="alert" className="rounded-2xl bg-danger-soft p-4 text-sm text-danger">{error}</p>}
    {result && <div className="space-y-4 border-t border-line pt-5">
      <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-base font-bold text-fg">Kết quả tìm kiếm <span className="ml-2 rounded-full bg-primary-soft px-2.5 py-1 text-xs text-primary">{result.context.passages.length} đoạn</span></h3>
      {result.embedding_mode === "fixture_test" && <span className="inline-flex items-center gap-1 rounded-full bg-warning-soft px-3 py-1.5 text-xs text-warning"><UiIcon name="info" size={14}/> Kết quả thử nghiệm, chưa phải tìm kiếm ngữ nghĩa thực</span>}</div>
      {result.context.passages.length === 0 && <div className="empty-state"><UiIcon name="search" size={29} className="mx-auto text-muted"/><p className="mt-3 font-bold">Chưa tìm thấy nội dung phù hợp</p><p className="mt-1 text-sm text-muted">Thử diễn đạt câu hỏi theo cách khác.</p></div>}
      <div className="grid gap-4">{result.context.passages.map(hit=><article key={hit.chunk.chunk_id} className="rounded-[22px] border border-line bg-surface p-5 transition hover:border-violet-200 hover:shadow-sm">
        <div className="mb-3 flex flex-wrap items-center gap-2"><span className="inline-flex items-center gap-1.5 rounded-lg bg-primary-soft px-3 py-1.5 text-xs font-bold text-primary"><UiIcon name="bookmark" size={15}/> Trang {hit.chunk.page_from}{hit.chunk.page_to!==hit.chunk.page_from ? `–${hit.chunk.page_to}` : ""}</span><span className="text-xs text-muted">Kết quả {hit.retrieval_rank}</span></div>
        <p className="whitespace-pre-wrap break-words text-sm leading-8 text-fg">{hit.chunk.text}</p>
        <div className="mt-3"><EvidenceButton target={{ documentId, source: { page: hit.chunk.page_from, quote: hit.chunk.text, chunkId: hit.chunk.chunk_id } }}/></div>
      </article>)}</div>
    </div>}
  </section>;
}
