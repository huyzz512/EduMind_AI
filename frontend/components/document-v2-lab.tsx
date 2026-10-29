"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import type { V2ArtifactResponse, V2GenerationKind, V2Job, V2PipelineStatus,
  V2Preparation, V2PublicArtifact, V2QuizResult, V2McqItem } from "@/lib/types";

const labels: Record<string, string> = {
  document_preflight: "Kiểm tra PDF", knowledge_prepare: "Trích xuất tri thức", learning_generate: "Tạo học liệu",
  queued: "Đang chờ", running: "Đang xử lý", completed: "Hoàn tất",
  failed: "Thất bại", cancelled: "Đã hủy",
  summary: "Tóm tắt", flashcard: "Flashcard", mindmap: "Sơ đồ tư duy", mcq: "Trắc nghiệm",
};
const ongoing = (job: V2Job) => job.status === "queued" || job.status === "running";
function safeError(err: unknown) {
  if (err instanceof ApiError && err.status === 503) return "Chức năng thử nghiệm v2 chưa được bật trên Backend.";
  return err instanceof Error ? err.message : "Không thể hoàn tất yêu cầu.";
}

function QuizPreview({ token, jobId, questions }: {
  token: string; jobId: string; questions: V2McqItem[];
}) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<V2QuizResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let mounted = true;
    setAnswers({}); setResult(null); setError(null);
    void api.v2QuizResult(token, jobId).then(value => { if (mounted) setResult(value); })
      .catch(err => { if (mounted && (!(err instanceof ApiError) || err.status !== 404)) setError(safeError(err)); });
    return () => { mounted = false; };
  }, [token, jobId]);
  const complete = questions.length > 0 && questions.every(q => Boolean(answers[q.item_id]));
  async function submit() {
    if (!complete || busy || result) return;
    setBusy(true); setError(null);
    try {
      const graded = await api.v2QuizSubmit(token, jobId,
        questions.map(q => ({ item_id: q.item_id, selected_option_id: answers[q.item_id] })));
      setResult(graded);
    } catch (err) { setError(safeError(err)); } finally { setBusy(false); }
  }
  return <div className="space-y-4" aria-label="Luyện tập thử nghiệm AI v2">
    <p className="soft-note text-sm">Chỉ câu hỏi đã vượt Quality Gate v2 mới được hiển thị. Đáp án và giải thích được giữ ở Backend cho đến khi nộp bài. Điểm này chưa cập nhật BKT v1.</p>
    {questions.map((q, idx) => {
      const review = result?.answers.find(a => a.item_id === q.item_id);
      return <fieldset key={q.item_id} disabled={Boolean(result)} className="rounded-2xl border border-line bg-surface-2 p-4 sm:p-5">
        <legend className="px-1 text-sm font-bold text-fg">Câu {idx + 1}: {q.question}</legend>
        <div className="mt-3 space-y-2">{q.options.map(o => <label key={o.option_id} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border p-3 text-sm ${answers[q.item_id] === o.option_id ? "border-primary bg-primary-soft text-fg" : "border-line bg-surface text-fg"}`}>
          <input type="radio" name={`v2-${jobId}-${q.item_id}`} value={o.option_id}
            checked={answers[q.item_id] === o.option_id}
            onChange={() => setAnswers(current => ({ ...current, [q.item_id]: o.option_id }))}
            className="h-4 w-4 accent-violet-600" />
          <span>{o.text}</span>
        </label>)}</div>
        {review && <div className={`mt-3 rounded-xl border p-3 text-sm ${review.is_correct ? "border-success/40 bg-success-soft" : "border-danger/40 bg-danger-soft"}`}>
          <strong className="flex items-center gap-2"><UiIcon name={review.is_correct ? "check" : "x"} size={16}/>{review.is_correct ? "Đúng" : "Sai"}</strong>
          <p className="mt-1">Đáp án: {q.options.find(option => option.option_id === review.correct_option_id)?.text ?? review.correct_option_id}</p>
          <p className="mt-1">{review.explanation}</p>
        </div>}
      </fieldset>;
    })}
    {result ? <p className="soft-note" role="status">Kết quả: {result.correct_count}/{result.total_questions} câu đúng ({result.score_percent}%). Chưa đồng bộ BKT.</p> :
      <button type="button" className="btn-primary min-h-11" disabled={!complete || busy} onClick={() => void submit()}>
        {busy ? "Đang chấm..." : `Nộp bài (${Object.keys(answers).length}/${questions.length})`}
      </button>}
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
  </div>;
}

function AcceptedArtifacts({ token, jobId, result }: { token: string; jobId: string; result: V2ArtifactResponse }) {
  const [flipped, setFlipped] = useState<Record<string, boolean>>({});
  const artifacts = result.artifacts ?? [];
  if (artifacts.length === 0) return <div className="soft-note" role="status">
    Job đã hoàn tất nhưng chưa có học liệu được chấp nhận. Kiểm tra Quality Gate, không thay bằng nội dung giả.
  </div>;
  const allMcq = artifacts.filter((a): a is Extract<V2PublicArtifact, {kind: "mcq"}> => a.kind === "mcq")
    .flatMap(a => a.items);
  return <div className="space-y-5">
    <h3 className="text-lg font-bold text-fg">Kết quả đạt kiểm định ({result.accepted} mục)</h3>
    {artifacts.filter(a => a.kind !== "mcq").map((artifact: V2PublicArtifact) => {
      if (artifact.kind === "summary") return <article key={artifact.artifact_id} className="subtle-card space-y-3">
        <h4 className="text-lg font-bold">{artifact.payload.title}</h4>
        <p className="max-w-prose whitespace-pre-wrap text-sm leading-7">{artifact.payload.display_content}</p>
        {artifact.payload.chapters.map((chapter, index) => <section key={index}><h5 className="font-semibold">{chapter.chapter}</h5><p className="max-w-prose whitespace-pre-wrap text-sm leading-7">{chapter.text}</p></section>)}
      </article>;
      if (artifact.kind === "flashcard") return <div key={artifact.artifact_id} className="grid gap-3 sm:grid-cols-2">
        {artifact.payload.items.map(card => {
          const key=`${artifact.artifact_id}:${card.item_id}`;
          return <button type="button" key={key} className="subtle-card min-h-36 text-left outline-offset-4 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
            aria-label={`Lật thẻ: ${card.front}`} onClick={() => setFlipped(p => ({ ...p,[key]:!p[key] }))}>
            <span className="block text-xs font-semibold text-primary">{flipped[key] ? "Mặt sau" : "Mặt trước"} · Nhấn để lật</span>
            <span className="mt-3 block whitespace-pre-wrap text-base font-medium leading-7 text-fg">{flipped[key] ? card.back : card.front}</span>
          </button>;
        })}
      </div>;
      if (artifact.kind === "mindmap") {
        const labelById=new Map(artifact.payload.nodes.map(n => [n.node_id,n.label]));
        return <section key={artifact.artifact_id} className="subtle-card space-y-4">
          <h4 className="font-bold">Khái niệm và quan hệ đã kiểm định</h4>
          <div className="flex flex-wrap gap-2">{artifact.payload.nodes.map(n => <span key={n.node_id} className="rounded-full border border-line bg-primary-soft px-3 py-2 text-sm text-fg">{n.label}</span>)}</div>
          <ul className="space-y-2 text-sm text-fg">{artifact.payload.edges.map((edge,i) => <li key={i} className="rounded-xl border border-line bg-surface p-3">
            <strong>{labelById.get(edge.source) ?? edge.source}</strong> — {edge.label} — <strong>{labelById.get(edge.target) ?? edge.target}</strong>
          </li>)}</ul>
          <p className="text-xs text-muted">Chỉ hiển thị các quan hệ thực có từ AI Core v2; không tự bổ sung đường nối.</p>
        </section>;
      }
      return null;
    })}
    {allMcq.length > 0 && <section className="subtle-card"><QuizPreview token={token} jobId={jobId} questions={allMcq}/></section>}
  </div>;
}

/** Explicit opt-in preview. All existing v1 tabs/Quiz continue independently. */
export function DocumentV2Lab({ documentId }: { documentId: string }) {
  const { token, signOut } = useAuth();
  const [status, setStatus] = useState<V2PipelineStatus | null>(null);
  const [jobs, setJobs] = useState<V2Job[]>([]);
  const [preparations, setPreparations] = useState<V2Preparation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<V2ArtifactResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [kind, setKind] = useState<V2GenerationKind>("summary");
  const [count, setCount] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const current = jobs.find(j => j.id === selectedId) ?? jobs[0] ?? null;
  const hasActive = jobs.some(ongoing);
  const ready = preparations.some(p => p.status === "ready" && p.document_hash === status?.document_hash);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      const [s, j, p] = await Promise.all([
        api.v2DocumentStatus(token, documentId), api.v2Jobs(token, documentId), api.v2Preparations(token, documentId),
      ]);
      setStatus(s); setJobs(j); setPreparations(p); setError(null);
      setSelectedId(prev => j.some(item => item.id === prev) ? prev : j[0]?.id ?? null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setError(safeError(err));
    } finally { setLoading(false); }
  }, [token, documentId, signOut]);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    if (!token || !hasActive) return;
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void refresh(); }, 4000);
    return () => window.clearInterval(timer);
  }, [token, hasActive, refresh]);
  useEffect(() => {
    let mounted=true;
    setArtifacts(null);
    if (token && current?.status === "completed" && current.job_type === "learning_generate" && status?.generation_enabled) {
      void api.v2Artifacts(token,current.id).then(res => { if(mounted)setArtifacts(res); })
        .catch(err => { if (mounted) setError(safeError(err)); });
    }
    return () => { mounted=false; };
  }, [token,current?.id,current?.status,current?.job_type,status?.generation_enabled]);

  async function addJob(jobType: V2Job["job_type"]) {
    if (!token || busy || hasActive || !status?.queue_preview_enabled) return;
    if (jobType !== "document_preflight" && !consent) {
      setError("Cần đồng ý gửi nội dung PDF đến Gemini trước khi thực hiện."); return;
    }
    setBusy(true); setError(null); setNotice(null);
    try {
      // Keep the key on a network error: a repeated click must not create an
      // additional paid Gemini job if the first request reached FastAPI.
      const attemptKey = `edumind-v2-pending:${documentId}:${jobType}:${jobType === "learning_generate" ? kind : ""}:${jobType === "learning_generate" ? count : 1}`;
      let key: string;
      try {
        key = window.sessionStorage.getItem(attemptKey) || `edumind-v2-${crypto.randomUUID()}`;
        window.sessionStorage.setItem(attemptKey, key);
      } catch { key = `edumind-v2-${crypto.randomUUID()}`; }
      const created = await api.v2SubmitJob(token, documentId, jobType,
        jobType !== "document_preflight", key, jobType === "learning_generate" ? kind : undefined, count);
      try { window.sessionStorage.removeItem(attemptKey); } catch { /* storage optional */ }
      setSelectedId(created.id);
      setNotice("Đã tiếp nhận công việc; có thể rời trang và quay lại để theo dõi.");
      await refresh();
    } catch (err) { setError(safeError(err)); }
    finally { setBusy(false); }
  }
  async function updateJob(action: "cancel" | "retry") {
    if (!token || !current || busy) return;
    setBusy(true); setError(null);
    try {
      if(action === "cancel") await api.v2Cancel(token,current.id);
      else await api.v2Retry(token,current.id);
      await refresh();
    } catch(err) { setError(safeError(err)); }
    finally { setBusy(false); }
  }
  const maxCount = kind === "flashcard" ? 10 : kind === "mcq" ? 5 : 1;

  return <div className="space-y-5">
    <section className="panel space-y-3">
      <p className="section-eyebrow">Giai đoạn 4 · Thử nghiệm có kiểm soát</p>
      <h2 className="text-2xl font-bold text-fg">AI Pipeline v2</h2>
      <p className="text-sm leading-7 text-muted">Theo dõi chuẩn bị tri thức, tạo học liệu bất đồng bộ và xem kết quả Quality Gate v2. Đây là khu vực thử nghiệm riêng, các mục học tập v1 vẫn hoạt động bình thường.</p>
      <div className="flex flex-wrap gap-2 text-xs font-semibold">
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Đang phục vụ: v1</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Worker: {status?.queue_preview_enabled ? "Sẵn sàng" : "Chưa bật"}</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Trích xuất: {status?.preparation_enabled ? "Đã bật" : "Chưa bật"}</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Sinh học liệu: {status?.generation_enabled ? "Đã bật" : "Chưa bật"}</span>
      </div>
      {loading && <p role="status" className="text-muted">Đang kiểm tra hệ thống...</p>}
      {error && <p role="alert" className="rounded-xl border border-danger/40 bg-danger-soft p-3 text-sm text-danger">{error}</p>}
      {notice && <p role="status" className="soft-note">{notice}</p>}
      <button type="button" className="btn-secondary min-h-11" onClick={() => void refresh()}><UiIcon name="refresh" size={17}/> Cập nhật trạng thái</button>
    </section>
    <section className="panel space-y-4">
      <h3 className="text-lg font-bold">Chuẩn bị và tạo học liệu</h3>
      <p className="text-sm text-muted">Tri thức v2: {ready ? "Đã chuẩn bị và lưu" : "Chưa sẵn sàng"} · {preparations.length} phiên bản chuẩn bị được ghi nhận</p>
      <label className="flex cursor-pointer items-start gap-3 rounded-xl bg-surface-2 p-3 text-sm">
        <input type="checkbox" className="mt-1 h-4 w-4 accent-violet-600" checked={consent} onChange={e => setConsent(e.target.checked)}/>
        <span>Tôi đồng ý gửi nội dung tài liệu đến Gemini cho thao tác tôi chủ động chọn; có thể phát sinh thời gian và chi phí API.</span>
      </label>
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn-secondary min-h-11" disabled={!status?.queue_preview_enabled || busy || hasActive} onClick={() => void addJob("document_preflight")}>Kiểm tra PDF</button>
        <button type="button" className="btn-secondary min-h-11" disabled={!status?.preparation_enabled || !status?.queue_preview_enabled || !consent || busy || hasActive} onClick={() => void addJob("knowledge_prepare")}>Chuẩn bị tri thức AI</button>
      </div>
      <div className="flex flex-wrap items-end gap-3 border-t border-line pt-4">
        <label className="space-y-1 text-sm">Loại học liệu
          <select className="input-field block min-w-40" value={kind} onChange={e => { const next=e.target.value as V2GenerationKind;setKind(next);setCount(1); }}>
            {(["summary","flashcard","mindmap","mcq"] as const).map(k => <option key={k} value={k}>{labels[k]}</option>)}
          </select>
        </label>
        <label className="space-y-1 text-sm">Số lượng
          <select className="input-field block min-w-28" value={Math.min(count,maxCount)} onChange={e => setCount(Number(e.target.value))}>
            {Array.from({length:maxCount},(_,i)=>i+1).map(n => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <button type="button" className="btn-primary min-h-11" disabled={!status?.queue_preview_enabled || !status?.generation_enabled || !ready || !consent || busy || hasActive} onClick={() => void addJob("learning_generate")}>Tạo bằng AI v2</button>
      </div>
      {!ready && <p className="text-sm text-muted">Cần chuẩn bị KnowledgeUnit hợp lệ trước khi tạo học liệu. Không thể bỏ qua Quality Gate.</p>}
    </section>
    <section className="panel space-y-4">
      <h3 className="text-lg font-bold">Công việc và tiến độ</h3>
      {!jobs.length ? <p className="text-sm text-muted">Chưa có công việc v2 trên tài liệu này.</p> : <>
        <label className="block space-y-2 text-sm">Chọn công việc (lưu trên Backend, có thể xem lại sau khi tải trang)
          <select className="input-field w-full" value={current?.id ?? ""} onChange={e => setSelectedId(e.target.value)}>
            {jobs.map(j => <option key={j.id} value={j.id}>{labels[j.job_type]} · {labels[j.status]} · {j.id.slice(0,8)}</option>)}
          </select>
        </label>
        {current && <div className="rounded-2xl border border-line bg-surface-2 p-4 space-y-3">
          <div className="flex flex-wrap justify-between gap-2"><strong>{labels[current.job_type]}</strong><span className="text-sm">{labels[current.status]}</span></div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-surface border border-line" role="progressbar" aria-valuenow={current.progress_percent} aria-valuemin={0} aria-valuemax={100} aria-label="Tiến độ xử lý AI">
            <div className="h-full rounded-full bg-primary transition-all" style={{width:`${Math.max(0,Math.min(100,current.progress_percent))}%`}}/>
          </div>
          <p className="text-xs text-muted">{current.progress_percent}% · Giai đoạn: {current.stage ?? "Đang chờ"} · Số lần thử: {current.attempts}</p>
          {current.result && <p className="text-sm">Kết quả: {current.result.accepted ?? current.result.units_valid ?? 0} mục đạt. {current.result.missing ? `Còn thiếu ${current.result.missing}.` : ""}</p>}
          {current.error?.code && <p role="alert" className="text-sm text-danger">Mã lỗi: {current.error.code}. {current.error.safe_detail ?? ""}</p>}
          <div className="flex flex-wrap gap-2">
            {ongoing(current) && <button type="button" className="btn-secondary min-h-11" disabled={busy} onClick={() => void updateJob("cancel")}>Yêu cầu hủy</button>}
            {current.status === "failed" && current.retry_count < 2 && <button type="button" className="btn-secondary min-h-11" disabled={busy} onClick={() => void updateJob("retry")}>Thử lại công việc</button>}
          </div>
        </div>}
      </>}
    </section>
    {current?.job_type === "learning_generate" && current.status === "completed" && artifacts &&
      <section className="panel space-y-4"><AcceptedArtifacts key={current.id} token={token ?? ""} jobId={current.id} result={artifacts}/></section>}
  </div>;
}
