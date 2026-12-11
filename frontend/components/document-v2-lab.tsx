"use client";
import { TokenSavings } from "@/components/token-savings";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { SelectField } from "@/components/select-field";
import { useStudy } from "@/components/study-provider";
import { cleanQuizOption } from "@/lib/text";
import { LoadingSkeleton, MasteryBar } from "@/components/motion-primitives";
import { isQualityReport, qualityWarningLabel } from "@/lib/data-quality";
import type { DocumentQualityReport } from "@/lib/types";
import { PipelineStepper, DataPreparationMetrics } from "@/components/pipeline-stepper";
import { aiServiceErrorMessage } from "@/lib/ai-errors";
import { reasonsForUser } from "@/lib/vi-labels";
import { startVisiblePolling } from "@/lib/polling";
import type { V2ArtifactResponse, V2GenerationKind, V2Job, V2PipelineStatus,
  V2Preparation, V2PublicArtifact, V2QuizResult, V2McqItem } from "@/lib/types";

const LearningMindmap = dynamic(() => import("@/components/learning-mindmap").then(module => module.LearningMindmap), {
  ssr: false, loading: () => <LoadingSkeleton label="Đang tải sơ đồ tư duy..." className="min-h-48"/>,
});

const labels: Record<string, string> = {
  document_preflight: "Kiểm tra PDF", knowledge_prepare: "Trích xuất tri thức", learning_generate: "Tạo học liệu",
  queued: "Đang chờ", running: "Đang xử lý", completed: "Hoàn tất",
  failed: "Thất bại", cancelled: "Đã hủy",
  summary: "Tóm tắt", flashcard: "Flashcard", mindmap: "Sơ đồ tư duy", mcq: "Trắc nghiệm",
  qa: "Hỏi đáp có nguồn", hybrid_retrieval: "Tìm và xếp hạng đoạn nguồn",
  pending: "Đang chờ", document_integrity: "Kiểm tra tài liệu",
  knowledge_preparation: "Trích xuất tri thức", loading_sources: "Đọc tri thức đã chuẩn bị",
  generation_and_quality: "Tạo và kiểm định học liệu", verified: "Đã kiểm định",
  retry_scheduled: "Chờ thử lại", waiting_for_preparation: "Chờ lượt trích xuất tri thức",
  attempts_exhausted: "Đã hết lượt thử",
};
const ongoing = (job: V2Job) => job.status === "queued" || job.status === "running";
function safeError(err: unknown) {
  if (err instanceof ApiError && err.status === 429) return "Đã đạt giới hạn công việc AI. Vui lòng chờ công việc hiện tại hoàn tất hoặc thử lại sau.";
  return err instanceof Error ? err.message : "Không thể hoàn tất yêu cầu.";
}

function QuizPreview({ token, jobId, questions }: {
  token: string; jobId: string; questions: V2McqItem[];
}) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const { refreshMastery } = useStudy();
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
      await refreshMastery();
    } catch (err) { setError(safeError(err)); } finally { setBusy(false); }
  }
  return <div className="space-y-4" aria-label="Luyện tập thử nghiệm AI v2">
    <p className="soft-note text-sm">Chỉ câu hỏi đã vượt Quality Gate v2 mới được hiển thị. Đáp án và giải thích được giữ ở Backend cho đến khi nộp bài. Kết quả mới được đồng bộ vào tiến độ ghi nhớ và Dashboard.</p>
    {questions.map((q, idx) => {
      const review = result?.answers.find(a => a.item_id === q.item_id);
      return <fieldset key={q.item_id} disabled={Boolean(result)} className="rounded-2xl border border-line bg-surface-2 p-4 sm:p-5">
        <legend className="px-1 text-sm font-bold text-fg">Câu {idx + 1}: {q.question}</legend>
        <div className="mt-3 space-y-2">{q.options.map(o => <label key={o.option_id} className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border p-3 text-sm ${answers[q.item_id] === o.option_id ? "border-primary bg-primary-soft text-fg" : "border-line bg-surface text-fg"}`}>
          <input type="radio" name={`v2-${jobId}-${q.item_id}`} value={o.option_id}
            checked={answers[q.item_id] === o.option_id}
            onChange={() => setAnswers(current => ({ ...current, [q.item_id]: o.option_id }))}
            className="h-4 w-4 accent-violet-600" />
          <span>{cleanQuizOption(o.text)}</span>
        </label>)}</div>
        {review && <div className={`mt-3 rounded-xl border p-3 text-sm ${review.is_correct ? "border-success/40 bg-success-soft" : "border-danger/40 bg-danger-soft"}`}>
          <strong className="flex items-center gap-2"><UiIcon name={review.is_correct ? "check" : "x"} size={16}/>{review.is_correct ? "Đúng" : "Sai"}</strong>
          <p className="mt-1">Đáp án: {q.options.find(option => option.option_id === review.correct_option_id)?.text ?? review.correct_option_id}</p>
          <p className="mt-1">{review.explanation}</p>{typeof review.mastery_next === "number" && <MasteryBar value={review.mastery_next} label="Mức nắm vững sau câu trả lời"/>}
        </div>}
      </fieldset>;
    })}
    {result ? <p className="soft-note" role="status">Kết quả: {result.correct_count}/{result.total_questions} câu đúng ({result.score_percent}%). {result.bkt_updated ? "Đã đồng bộ BKT và Dashboard." : "Kết quả cũ chưa có dữ liệu BKT."}</p> :
      <button type="button" className="btn-primary min-h-11" disabled={!complete || busy} onClick={() => void submit()}>
        {busy ? "Đang chấm..." : `Nộp bài (${Object.keys(answers).length}/${questions.length})`}
      </button>}
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
  </div>;
}

function SourcePages({ documentId, artifact }: {documentId: string; artifact: V2PublicArtifact}) {
  if (!artifact.source_pages?.length) return null;
  return <div className="flex flex-wrap items-center gap-2 pt-3 text-xs" aria-label="Trang PDF làm nguồn">
    <span className="text-muted">Đối chiếu PDF:</span>
    {artifact.source_pages.map(page => <Link key={`${page.page_from}-${page.page_to}`}
      href={`/documents/${encodeURIComponent(documentId)}?page=${page.page_from}`}
      className="rounded-lg border border-line bg-primary-soft px-3 py-2 font-semibold text-primary">
      Trang {page.page_from}{page.page_to !== page.page_from ? `–${page.page_to}` : ""}
    </Link>)}
  </div>;
}

function AcceptedArtifacts({ token, jobId, documentId, result }: { token: string; jobId: string; documentId: string; result: V2ArtifactResponse }) {
  const [flipped, setFlipped] = useState<Record<string, boolean>>({});
  const artifacts = result.artifacts ?? [];
  if (artifacts.length === 0) return <div className="soft-note" role="status">
    <p>Job đã hoàn tất nhưng chưa có học liệu được chấp nhận.</p>
    {result.quality?.reasons.length ? <ul className="mt-2 list-disc pl-5">{reasonsForUser(result.quality.reasons.map(reason => reason.code)).map(reason => <li key={reason}>{reason}</li>)}</ul> :
      <p className="mt-2">Nội dung cần được kiểm tra thêm trước khi công bố.</p>}
  </div>;
  const allMcq = artifacts.filter((a): a is Extract<V2PublicArtifact, {kind: "mcq"}> => a.kind === "mcq")
    .flatMap(a => a.items);
  return <div className="space-y-5">
    <h3 className="text-lg font-bold text-fg">{result.abstained ? "Chưa đủ bằng chứng để trả lời" : `Kết quả đạt kiểm định (${result.accepted}${result.requested ? `/${result.requested}` : ""} mục)`}</h3>
    {!result.abstained && result.quality?.reasons.length ? <div className="soft-note text-sm"><p>Một số nội dung cần kiểm tra thêm:</p>
      <ul className="mt-2 list-disc pl-5">{reasonsForUser(result.quality.reasons.map(reason => reason.code)).map(reason => <li key={reason}>{reason}</li>)}</ul></div> : null}
    {artifacts.filter(a => a.kind !== "mcq").map((artifact: V2PublicArtifact) => {
      if (artifact.kind === "qa") return <article key={artifact.artifact_id} className="subtle-card" role={artifact.payload.abstained ? "status" : undefined}>
        <p className="max-w-prose whitespace-pre-wrap text-sm leading-7">{artifact.payload.answer}</p>
        <SourcePages documentId={documentId} artifact={artifact}/>
      </article>;
      if (artifact.kind === "summary") return <article key={artifact.artifact_id} className="subtle-card space-y-3">
        <h4 className="text-lg font-bold">{artifact.payload.title}</h4>
        <p className="max-w-prose whitespace-pre-wrap text-sm leading-7">{artifact.payload.display_content}</p>
        {artifact.payload.chapters.map((chapter, index) => <section key={index}><h5 className="font-semibold">{chapter.chapter}</h5><p className="max-w-prose whitespace-pre-wrap text-sm leading-7">{chapter.text}</p></section>)}
        <SourcePages documentId={documentId} artifact={artifact}/>
      </article>;
      if (artifact.kind === "flashcard") return <section key={artifact.artifact_id}><div className="grid gap-3 sm:grid-cols-2">
        {artifact.payload.items.map(card => {
          const key=`${artifact.artifact_id}:${card.item_id}`;
          return <button type="button" key={key} className="subtle-card min-h-36 text-left outline-offset-4 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
            aria-label={`Lật thẻ: ${card.front}`} onClick={() => setFlipped(p => ({ ...p,[key]:!p[key] }))}>
            <span className="block text-xs font-semibold text-primary">{flipped[key] ? "Mặt sau" : "Mặt trước"} · Nhấn để lật</span>
            <span className="mt-3 block whitespace-pre-wrap text-base font-medium leading-7 text-fg">{flipped[key] ? card.back : card.front}</span>
          </button>;
        })}
      </div><SourcePages documentId={documentId} artifact={artifact}/></section>;
      if (artifact.kind === "mindmap") {
        return <section key={artifact.artifact_id} className="subtle-card space-y-4">
          <h4 className="font-bold">Khái niệm và quan hệ đã kiểm định</h4>
          <LearningMindmap documentId={documentId} sourcePage={artifact.source_pages?.[0]?.page_from} content={{kind: "mindmap",
            nodes: artifact.payload.nodes.map(node => ({...node, evidence_ids: node.evidence_ids ?? []})),
            edges: artifact.payload.edges.map(edge => ({...edge, evidence_ids: edge.evidence_ids ?? []}))}}/>
          <SourcePages documentId={documentId} artifact={artifact}/>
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
  const [qualityReport,setQualityReport] = useState<DocumentQualityReport|null>(null);
  const [qualityError,setQualityError] = useState("");
  const [status, setStatus] = useState<V2PipelineStatus | null>(null);
  const [jobs, setJobs] = useState<V2Job[]>([]);
  const [preparations, setPreparations] = useState<V2Preparation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<V2ArtifactResponse | null>(null);
  const [artifactAttempt, setArtifactAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [kind, setKind] = useState<V2GenerationKind>("summary");
  const [count, setCount] = useState(1);
  const [question, setQuestion] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [readError, setReadError] = useState<string | null>(null);
  const refreshController = useRef<AbortController | null>(null);
  const actionPending = useRef(false);
  const current = jobs.find(j => j.id === selectedId) ?? jobs[0] ?? null;
  const hasActive = jobs.some(ongoing);
  const ready = preparations.some(p => p.status === "ready" && p.document_hash === status?.document_hash);

  const refresh = useCallback(async () => {
    if (!token) return;
    refreshController.current?.abort();
    const controller = new AbortController();
    refreshController.current = controller;
    try {
      const [s, j, p, q] = await Promise.all([
        api.v2DocumentStatus(token, documentId, controller.signal), api.v2Jobs(token, documentId, controller.signal), api.v2Preparations(token, documentId, controller.signal),
        api.documentQuality(token,documentId,controller.signal).catch(error=>error),
      ]);
      if (controller.signal.aborted) return;
      setStatus(s); setJobs(j); setPreparations(p); setReadError(null);
      if(isQualityReport(q)&&q.document_id===documentId){setQualityReport(q);setQualityError("");}
      else {setQualityReport(null);setQualityError("Không đọc được báo cáo chất lượng. Hãy cập nhật trạng thái để thử lại.");}
      setSelectedId(prev => j.some(item => item.id === prev) ? prev : j[0]?.id ?? null);
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) { signOut(); return; }
      setReadError(safeError(err));
    } finally { if (!controller.signal.aborted) setLoading(false); }
  }, [token, documentId, signOut]);
  useEffect(() => { void refresh(); return () => refreshController.current?.abort(); }, [refresh]);
  useEffect(() => {
    if (!token || (!hasActive && !readError && !(status?.queue_preview_enabled && !status.worker_online) && !(kind === "qa" && status?.qa_preview_enabled && !status.qa_worker_online))) return;
    return startVisiblePolling(refresh, 4000);
  }, [token, hasActive, kind, readError, status?.queue_preview_enabled, status?.worker_online, status?.qa_preview_enabled, status?.qa_worker_online, refresh]);
  useEffect(() => {
    let mounted=true;
    const controller = new AbortController();
    setArtifacts(null);
    if (token && current?.status === "completed" && current.job_type === "learning_generate" && status?.generation_enabled) {
      void api.v2Artifacts(token,current.id,controller.signal).then(res => { if(mounted)setArtifacts(res); })
        .catch(err => {
          if (!mounted || controller.signal.aborted) return;
          if (err instanceof ApiError && err.status === 401) signOut();
          else setError(safeError(err));
        });
    }
    return () => { mounted=false; controller.abort(); };
  }, [token,current?.id,current?.status,current?.job_type,status?.generation_enabled,artifactAttempt,signOut]);

  async function addJob(jobType: V2Job["job_type"]) {
    if (!token || actionPending.current || busy || hasActive || !status?.queue_preview_enabled) return;
    if (jobType !== "document_preflight" && !consent) {
      setError("Cần đồng ý gửi nội dung PDF đến OpenAI trước khi thực hiện."); return;
    }
    if (jobType === "learning_generate" && kind === "qa" &&
        (question.trim().length < 2 || question.trim().length > 1000 || !status.qa_worker_online || !status.reranker_configured)) {
      setError("Nhập câu hỏi từ 2 đến 1000 ký tự và chờ mô hình hỏi đáp sẵn sàng."); return;
    }
    actionPending.current = true;
    setBusy(true); setError(null); setNotice(null);
    try {
      // Keep the key on a network error: a repeated click must not create an
      // additional paid OpenAI job if the first request reached FastAPI.
      const questionHash = jobType === "learning_generate" && kind === "qa"
        ? Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(question.trim()))))
          .map(byte => byte.toString(16).padStart(2, "0")).join("") : "";
      const attemptKey = `edumind-v2-pending:${documentId}:${jobType}:${jobType === "learning_generate" ? kind : ""}:${jobType === "learning_generate" ? count : 1}${questionHash ? `:${questionHash}` : ""}`;
      let key: string;
      try {
        key = window.sessionStorage.getItem(attemptKey) || `edumind-v2-${crypto.randomUUID()}`;
        window.sessionStorage.setItem(attemptKey, key);
      } catch { key = `edumind-v2-${crypto.randomUUID()}`; }
      const created = await api.v2SubmitJob(token, documentId, jobType,
        jobType !== "document_preflight", key, jobType === "learning_generate" ? kind : undefined, count,
        kind === "qa" ? question.trim() : undefined);
      try { window.sessionStorage.removeItem(attemptKey); } catch { /* storage optional */ }
      setSelectedId(created.id);
      setNotice("Đã tiếp nhận công việc; có thể rời trang và quay lại để theo dõi.");
      await refresh();
    } catch (err) { setError(safeError(err)); }
    finally { actionPending.current = false; setBusy(false); }
  }
  async function updateJob(action: "cancel" | "retry") {
    if (!token || !current || busy || actionPending.current) return;
    actionPending.current = true;
    setBusy(true); setError(null);
    try {
      if(action === "cancel") await api.v2Cancel(token,current.id);
      else await api.v2Retry(token,current.id);
      await refresh();
    } catch(err) { setError(safeError(err)); await refresh(); }
    finally { actionPending.current = false; setBusy(false); }
  }
  const maxCount = kind === "flashcard" ? 10 : kind === "mcq" ? 5 : 1;

  return <div className="space-y-5">
    <section className="panel space-y-3">
      <p className="section-eyebrow">Giai đoạn 4 · Thử nghiệm có kiểm soát</p>
      <h2 className="text-2xl font-bold text-fg">AI Pipeline v2</h2>
      <PipelineStepper job={current} report={qualityReport}/>
      <TokenSavings/>
      {qualityReport && <><DataPreparationMetrics report={qualityReport}/>
        <ul className="space-y-1 text-xs text-muted">{Object.entries(qualityReport.warning_counts).map(([code,count])=><li key={code}>{qualityWarningLabel(code)} · {count} trang</li>)}</ul></>}
      {qualityError && <p role="alert" className="soft-note">{qualityError}</p>}
      <p className="text-sm leading-7 text-muted">Theo dõi chuẩn bị tri thức, tạo học liệu bất đồng bộ và xem kết quả Quality Gate v2. Đây là khu vực thử nghiệm riêng, các mục học tập v1 vẫn hoạt động bình thường.</p>
      <div className="flex flex-wrap gap-2 text-xs font-semibold">
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Đang phục vụ: v1</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Worker: {!status?.queue_preview_enabled ? "Chưa bật" : status.worker_online ? "Đang hoạt động" : "Chưa ghi nhận kết nối"}</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Trích xuất: {status?.preparation_enabled ? "Đã bật" : "Chưa bật"}</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Sinh học liệu: {status?.generation_enabled ? "Đã bật" : "Chưa bật"}</span>
        <span className="rounded-full bg-surface-2 px-3 py-2 text-fg">Hỏi đáp: {!status?.qa_preview_enabled ? "Chưa bật" : status.qa_worker_online && status.reranker_configured ? "Sẵn sàng thử nghiệm" : "Đang chờ mô hình"}</span>
      </div>
      {loading && <LoadingSkeleton label="Đang kiểm tra hệ thống..."/>}
      {(error || readError) && <div role="alert" className="rounded-xl border border-danger/40 bg-danger-soft p-3 text-sm text-danger"><p>{error || readError}</p><button type="button" className="btn-secondary mt-3" disabled={busy || loading} onClick={() => { setError(null); setLoading(true); setArtifactAttempt(v => v + 1); void refresh(); }}>Thử tải lại trạng thái</button></div>}
      {notice && <p role="status" className="soft-note">{notice}</p>}
      <button type="button" className="btn-secondary min-h-11" onClick={() => void refresh()}><UiIcon name="refresh" size={17}/> Cập nhật trạng thái</button>
    </section>
    <section className="panel space-y-4">
      <h3 className="text-lg font-bold">Chuẩn bị và tạo học liệu</h3>
      <p className="text-sm text-muted">Tri thức v2: {ready ? "Đã chuẩn bị và lưu" : "Chưa sẵn sàng"} · {preparations.length} phiên bản chuẩn bị được ghi nhận</p>
      <label className="flex cursor-pointer items-start gap-3 rounded-xl bg-surface-2 p-3 text-sm">
        <input type="checkbox" className="mt-1 h-4 w-4 accent-violet-600" checked={consent} onChange={e => setConsent(e.target.checked)}/>
        <span>Tôi đồng ý gửi nội dung tài liệu đến OpenAI cho thao tác tôi chủ động chọn; có thể phát sinh thời gian và chi phí API.</span>
      </label>
      <div className="flex flex-wrap gap-3">
        <button type="button" className="btn-secondary min-h-11" disabled={!status?.queue_preview_enabled || busy || hasActive} onClick={() => void addJob("document_preflight")}>Kiểm tra PDF</button>
        <button type="button" className="btn-secondary min-h-11" disabled={!status?.preparation_enabled || !status?.queue_preview_enabled || !consent || busy || hasActive} onClick={() => void addJob("knowledge_prepare")}>Chuẩn bị tri thức AI</button>
      </div>
      <div className="flex flex-wrap items-end gap-3 border-t border-line pt-4">
        <div className="w-full min-w-0 sm:w-56"><label htmlFor="v2-kind" className="edm-filter-label">Loại học liệu</label>
          <SelectField id="v2-kind" label="Loại học liệu AI v2" value={kind}
            onChange={value => {setKind(value as V2GenerationKind);setCount(1);}}
            options={(["summary","flashcard","mindmap","mcq","qa"] as const).map(value=>({value,label:labels[value]}))}/>
        </div>
        <div className="w-full min-w-0 sm:w-32"><label htmlFor="v2-count" className="edm-filter-label">Số lượng</label>
          <SelectField id="v2-count" label="Số lượng học liệu" value={String(Math.min(count,maxCount))}
            onChange={value=>setCount(Number(value))}
            options={Array.from({length:maxCount},(_,i)=>({value:String(i+1),label:String(i+1)}))}/>
        </div>
        <button type="button" className="btn-primary min-h-11" disabled={!status?.queue_preview_enabled || !status?.generation_enabled || !ready || !consent || busy || hasActive || (kind === "qa" && (!status.qa_preview_enabled || !status.qa_worker_online || !status.reranker_configured || question.trim().length < 2))} onClick={() => void addJob("learning_generate")}>{kind === "qa" ? "Gửi câu hỏi" : "Tạo bằng AI v2"}</button>
      </div>
      {kind === "qa" && <label className="block space-y-2 text-sm">Câu hỏi về tài liệu
        <textarea className="input-field block min-h-24 w-full" maxLength={1000} value={question} onChange={e => setQuestion(e.target.value)} placeholder="Ví dụ: Học có giám sát khác học không giám sát như thế nào?"/>
        <span className="block text-xs text-muted">Câu trả lời phải có bằng chứng từ PDF. Nếu thiếu nguồn, hệ thống sẽ báo chưa đủ thông tin. Chất lượng hỏi đáp tiếng Việt đang chờ bộ đánh giá có người chấm.</span>
      </label>}
      {!ready && <p className="text-sm text-muted">Cần chuẩn bị KnowledgeUnit hợp lệ trước khi tạo học liệu. Không thể bỏ qua Quality Gate.</p>}
    </section>
    <section className="panel space-y-4">
      <h3 className="text-lg font-bold">Công việc và tiến độ</h3>
      {!jobs.length ? <p className="text-sm text-muted">Chưa có công việc v2 trên tài liệu này.</p> : <>
        <div><label htmlFor="v2-job" className="edm-filter-label">Chọn công việc đã lưu</label>
          <SelectField id="v2-job" label="Chọn công việc AI v2" value={current?.id ?? ""} onChange={setSelectedId}
            options={jobs.map(j=>({value:j.id,label:`${labels[j.job_type]} · ${labels[j.status]}`,
              description:`Mã ${j.id.slice(0,8)} · Tiến độ ${j.progress_percent}%`}))}/>
          <p className="mt-2 text-xs text-muted">Có thể tải lại trang hoặc quay lại sau để xem tiến độ.</p>
        </div>
        {current && <div className="rounded-2xl border border-line bg-surface-2 p-4 space-y-3">
          <div className="flex flex-wrap justify-between gap-2"><strong>{labels[current.job_type]}</strong><span className="text-sm">{labels[current.status]}</span></div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-surface border border-line" role="progressbar" aria-valuenow={current.progress_percent} aria-valuemin={0} aria-valuemax={100} aria-label="Tiến độ xử lý AI">
            <div className="edm-progress-fill h-full rounded-full bg-primary" style={{transform:`scaleX(${Math.max(0,Math.min(100,current.progress_percent))/100})`}}/>
          </div>
          <p className="text-xs text-muted">{current.progress_percent}% · Giai đoạn: {labels[current.stage ?? "pending"] ?? "Đang xử lý"} · Số lần thử: {current.attempts}</p>
          {current.result && <p className="text-sm">{current.result.abstained ? "Chưa đủ bằng chứng trong PDF để trả lời câu hỏi này." : `Kết quả: ${current.result.accepted ?? current.result.units_valid ?? 0} mục đạt. ${current.result.missing ? `Còn thiếu ${current.result.missing}.` : ""}`}</p>}
          {current.error?.code && <p role="alert" className="text-sm text-danger">{aiServiceErrorMessage(current.error)} Mã công việc: {current.id.slice(0, 8)}.</p>}
          <div className="flex flex-wrap gap-2">
            {ongoing(current) && <button type="button" className="btn-secondary min-h-11" disabled={busy || current.cancel_requested} onClick={() => void updateJob("cancel")}>{current.cancel_requested ? "Đang chờ hủy" : "Yêu cầu hủy"}</button>}
            {current.status === "failed" && current.retry_count < 2 && <button type="button" className="btn-secondary min-h-11" disabled={busy} onClick={() => void updateJob("retry")}>Thử lại công việc</button>}
          </div>
        </div>}
      </>}
    </section>
    {current?.job_type === "learning_generate" && current.status === "completed" && artifacts &&
      <section className="panel space-y-4"><AcceptedArtifacts key={current.id} token={token ?? ""} jobId={current.id} documentId={documentId} result={artifacts}/></section>}
    {current?.job_type === "learning_generate" && current.status === "completed" && status?.generation_enabled && !artifacts && !error &&
      <LoadingSkeleton label="Đang tải học liệu đã kiểm định..." className="min-h-48"/>}
  </div>;
}
