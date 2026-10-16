"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { LearningMindmap } from "@/components/learning-mindmap";
import type { ArtifactType, LearningArtifact } from "@/lib/types";

function LearningCard({ item }: { item: LearningArtifact }) {
  const [flipped, setFlipped] = useState(false);
  const content = item.payload;
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap justify-between gap-2">
        <strong className="text-navy">{item.artifact_type.toUpperCase()} · {item.topic}</strong>
        <span className="rounded-lg bg-slate-100 px-2 py-1 text-xs">{item.status}</span>
      </div>
      <p className="mt-2 text-xs text-slate-500">{item.mode === "fixture_test" ? "MÔ PHỎNG / fixture: không phải AI thật" : "LLM thật; Gate mới là kiểm tra kỹ thuật, chưa có người duyệt"} · DQS {item.dqs === null ? "chưa đánh giá đầy đủ" : item.dqs.toFixed(3)}</p>
      {item.status !== "accepted" && (
        <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">Học liệu chưa qua Quality Gate. Không hiển thị nội dung như học liệu đã qua kiểm tra kỹ thuật. {item.rejection_reasons.join(", ") || item.warnings.join(", ")}</p>
      )}
      {content?.kind === "summary" && (
        <div className="mt-4 space-y-2 text-sm text-slate-800">
          <h3 className="font-bold">{content.title}</h3>
          <p className="whitespace-pre-wrap leading-7">{content.summary_text}</p>
          <ul className="list-disc space-y-1 pl-5">{content.key_points.map((p, i) => <li key={i}>{p}</li>)}</ul>
        </div>
      )}
      {content?.kind === "flashcard" && (
        <div className="mt-4 rounded-2xl border border-teal-200 bg-teal-50 p-4 text-sm">
          <p className="mb-2 text-xs font-bold text-teal-700">{flipped ? "MẶT SAU" : "MẶT TRƯỚC"}</p>
          <p className="whitespace-pre-wrap text-slate-900">{flipped ? content.back : content.front}</p>
          <button type="button" className="btn-secondary mt-4 text-sm" onClick={() => setFlipped(!flipped)}>Lật thẻ</button>
        </div>
      )}
      {content?.kind === "mindmap" && <div className="mt-4"><LearningMindmap content={content}/></div>}
      {item.evidence_ids.length > 0 && (
        <details className="mt-3 text-xs text-slate-500">
          <summary className="cursor-pointer font-semibold">Bằng chứng nguồn ({item.evidence_ids.length})</summary>
          <p className="mt-2 break-all">{item.evidence_ids.join(", ")}</p>
        </details>
      )}
    </article>
  );
}

export function DocumentLearning({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token, signOut } = useAuth();
  const [kind, setKind] = useState<ArtifactType>("summary");
  const [query, setQuery] = useState("Nội dung trọng tâm của tài liệu");
  const [topic, setTopic] = useState("Kiến thức trong PDF");
  const [items, setItems] = useState<LearningArtifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    if (!token) return;
    try { setItems(await api.listLearning(token, documentId)); }
    catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(e instanceof Error ? e.message : "Không tải được học liệu.");
    }
  }, [token, documentId, signOut]);
  useEffect(() => { void load(); }, [load]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true); setError(null);
    try {
      await api.generateLearning(token, documentId, kind, query.trim(), topic.trim(), consent);
      await load();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(e instanceof Error ? e.message : "Không tạo được học liệu.");
    } finally { setBusy(false); }
  }

  return (
    <section className="panel space-y-4">
      <div><h2 className="text-xl font-bold text-navy">Học liệu từ PDF</h2>
        <p className="text-sm text-slate-500">Bước 8: Summary, Flashcard, Mindmap, kiểm định nguồn trước khi hiển thị.</p>
      </div>
      <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">Cần xử lý PDF và lập chỉ mục vector ở Bước 7 trước. Chế độ fixture chỉ để thử quy trình, không phải sinh nội dung bằng Gemini.</p>
      <form onSubmit={(e) => void submit(e)} className="space-y-3">
        <div className="flex flex-wrap gap-2">
          {(["summary", "flashcard", "mindmap"] as const).map(value => (
            <button key={value} type="button" onClick={() => setKind(value)} className={kind === value ? "btn-primary text-sm" : "btn-secondary text-sm"}>{value}</button>
          ))}
        </div>
        <label className="block text-sm font-semibold text-navy">Chủ đề
          <input className="mt-1 w-full rounded-xl border border-slate-300 p-3 font-normal" value={topic} onChange={e => setTopic(e.target.value)} required minLength={2} maxLength={200}/>
        </label>
        <label className="block text-sm font-semibold text-navy">Truy vấn tìm nguồn
          <input className="mt-1 w-full rounded-xl border border-slate-300 p-3 font-normal" value={query} onChange={e => setQuery(e.target.value)} required minLength={2} maxLength={500}/>
        </label>
        <label className="flex items-start gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} className="mt-1"/>
          Tôi có quyền xử lý tài liệu và đồng ý gửi các đoạn PDF đã tìm được tới dịch vụ AI bên ngoài khi Backend bật real_model (có thể phát sinh phí).
        </label>
        <button type="submit" className="btn-primary" disabled={!hasChunks || !token || busy}>{busy ? "Đang tạo học liệu..." : "Tạo học liệu có kiểm định"}</button>
        <button type="button" className="btn-secondary ml-2" onClick={() => void load()} disabled={busy}>Làm mới</button>
      </form>
      {error && <p role="alert" className="text-sm text-rose-700">{error}</p>}
      {items.length === 0 ? <p className="text-sm text-slate-500">Chưa có học liệu đã lưu.</p> : (
        <div className="space-y-4">{items.map(item => <LearningCard key={item.id} item={item}/>)}</div>
      )}
    </section>
  );
}
