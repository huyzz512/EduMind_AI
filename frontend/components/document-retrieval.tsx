"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import type { RetrievalSearchResponse } from "@/lib/types";

/** Step 7 shows retrieved PDF evidence, not a model-generated answer. */
export function DocumentRetrieval({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token } = useAuth();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<RetrievalSearchResponse | null>(null);
  const [indexed, setIndexed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const index = async () => {
    if (!token) return;
    setBusy(true); setError(null);
    try {
      await api.indexDocument(token, documentId);
      setIndexed(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không lập chỉ mục được.");
    } finally { setBusy(false); }
  };

  const search = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!token || !query.trim()) return;
    setBusy(true); setError(null); setResult(null);
    try {
      const data = await api.searchChunks(token, documentId, query.trim());
      setResult(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không tìm kiếm được.");
    } finally { setBusy(false); }
  };

  return (
    <section className="panel space-y-4">
      <div>
        <h2 className="text-xl font-bold text-navy">Tìm kiếm kiến thức trong PDF</h2>
        <p className="mt-1 text-sm text-slate-500">Bước 7: pgvector + AI Core retrieval. Chỉ trả đoạn nguồn và trang PDF; chưa sinh câu trả lời bằng LLM.</p>
      </div>
      <button type="button" className="btn-secondary text-sm" onClick={() => void index()} disabled={!hasChunks || busy || !token}>
        {busy ? "Đang xử lý..." : "Lập chỉ mục vector cho PDF"}
      </button>
      {indexed && <p className="text-sm text-teal-700">Đã gửi dữ liệu vào vector index theo cấu hình hiện tại.</p>}
      <form onSubmit={(e) => void search(e)} className="flex flex-col gap-2 sm:flex-row">
        <label htmlFor="retrieval-query" className="sr-only">Nội dung cần tìm</label>
        <input id="retrieval-query" className="min-w-0 flex-1 rounded-xl border border-slate-300 p-3 text-sm"
          value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Ví dụ: Router hoạt động như thế nào?" required minLength={2} maxLength={1000} />
        <button className="btn-primary" type="submit" disabled={!token || busy || !hasChunks}>Tìm nguồn</button>
      </form>
      {error && <p role="alert" className="text-sm text-rose-700">{error}</p>}
      {result && (
        <div className="space-y-3">
          {result.embedding_mode === "fixture_test" && (
            <p className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
              Chế độ thử nghiệm token-hash: đây KHÔNG phải BGE-M3 hay kết quả semantic retrieval thực.
            </p>
          )}
          <p className="text-sm text-slate-600">Trạng thái: {result.context.status} · {result.context.passages.length} đoạn nguồn · {result.context.token_count} token (ước tính whitespace-v1)</p>
          {result.context.passages.length === 0 && <p className="text-sm">Không tìm thấy đoạn phù hợp trong phần dữ liệu đã lập chỉ mục.</p>}
          {result.context.passages.map((hit) => (
            <article key={hit.chunk.chunk_id} className="rounded-xl border border-slate-200 p-4">
              <p className="mb-2 text-sm font-semibold text-teal-700">Nguồn {hit.retrieval_rank} · Trang {hit.chunk.page_from}–{hit.chunk.page_to} · Similarity {hit.similarity_score.toFixed(3)}</p>
              <p className="whitespace-pre-wrap text-sm leading-7">{hit.chunk.text}</p>
              <p className="mt-2 break-all text-xs text-slate-500">Chunk ID: {hit.chunk.chunk_id}</p>
            </article>
          ))}
          <p className="text-xs text-slate-500">Similarity không phải xác suất câu trả lời đúng. Trích dẫn nguồn không đồng nghĩa AI đã xác minh mọi phát biểu.</p>
        </div>
      )}
    </section>
  );
}
