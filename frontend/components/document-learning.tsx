"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import dynamic from "next/dynamic";
import { TopicPicker } from "@/components/topic-picker";
import { UiIcon } from "@/components/ui-icon";
import { EvidenceButton } from "@/components/evidence-button";
import { reasonsForUser } from "@/lib/vi-labels";
import { readableSentence, summaryBlocks, readableParagraphs, displayKeyPoints, displaySummaryTitle } from "@/lib/text";
import { aiTopicRequest, buildTopicSuggestions, mergeTopicSuggestions, parseAiTopicSuggestions, topicQuestion, learningErrorMessage } from "@/lib/topic-suggestions";
import type { ArtifactType, LearningArtifact, SummaryPayload } from "@/lib/types";

const LearningMindmap = dynamic(() => import("@/components/learning-mindmap").then(module => module.LearningMindmap), {
  ssr: false, loading: () => <p role="status" className="soft-note">Đang tải sơ đồ tư duy...</p>,
});

const labels: Record<ArtifactType, string> = {
  summary: "Tóm tắt", flashcard: "Thẻ ghi nhớ", mindmap: "Sơ đồ tư duy", mcq: "Trắc nghiệm",
};

/** Source-preserving typography: joins soft PDF lines without rewriting information. */
function SummaryContent({ data }: { data: SummaryPayload }) {
  const blocks = summaryBlocks(data.summary_text);
  const points = displayKeyPoints(data.key_points);
  return <div className="space-y-3.5">
    <h4 className="text-xl font-bold leading-snug tracking-tight text-fg dark:text-white">{displaySummaryTitle(data.title)}</h4>
    <div className="edm-summary-body space-y-3 text-[15px] leading-7 text-fg dark:text-slate-200">
      {blocks.map((block, index) => {
        if (block.kind === "heading") return <h5 key={index} className="pt-3 text-base font-bold leading-7 text-fg dark:text-slate-100">{block.text}</h5>;
        if (block.kind === "bullet") return <div key={index} className="flex items-start gap-3 pl-1"><span aria-hidden="true" className="mt-3 h-1.5 w-1.5 shrink-0 rounded-full bg-violet-500"/><p>{block.text}</p></div>;
        return <p key={index} className="break-words text-left [text-wrap:pretty]">{block.text}</p>;
      })}
    </div>
    {points.length > 0 ? <section className="edm-keypoints rounded-xl border border-primary/20 bg-primary-soft/70 p-3.5 sm:p-4 dark:border-violet-500/30 dark:bg-violet-500/10" aria-label="Các ý chính cần ghi nhớ">
      <h5 className="mb-3 text-base font-bold leading-7 text-primary dark:text-violet-100">Các ý chính cần ghi nhớ</h5>
      <ol className="space-y-3">{points.map((point, i) => <li key={i} className="edm-keypoint flex min-w-0 items-start gap-3 rounded-xl border border-primary/20 bg-surface/90 p-3.5 sm:p-4 dark:border-violet-500/20 dark:bg-slate-900/80">
        <span aria-hidden="true" className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-violet-100 text-xs font-bold text-primary dark:bg-violet-500/20 dark:text-violet-100">{i + 1}</span>
        <div className="edm-keypoint-text min-w-0 flex-1 space-y-2 text-sm leading-7 text-fg dark:text-slate-100">{readableParagraphs(point, 260).map((part, j) => <p key={j} className="m-0">{part}</p>)}</div>
      </li>)}</ol>
    </section> : <p className="rounded-xl border border-dashed border-line bg-surface-2 p-4 text-sm leading-7 text-muted dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-300">Tài liệu chưa có ý chính đủ rõ ràng để hiển thị. Hãy đối chiếu phần tóm tắt và PDF gốc hoặc tạo lại bằng mô hình AI đã cấu hình.</p>}
  </div>;
}

function LearningCard({ item }: { item: LearningArtifact }) {
  const { user } = useAuth();
  const [flipped, setFlipped] = useState(false);
  const [recall, setRecall] = useState<"remembered" | "review" | null>(null);
  useEffect(() => {
    setRecall(null);
    if (!user || item.artifact_type !== "flashcard") return;
    try {
      const raw = window.localStorage.getItem(`edumind:flashcard:${user.id}:${item.document_id}:${item.id}`);
      const state: unknown = raw ? JSON.parse(raw) : null;
      if (state && typeof state === "object" && "recall" in state) {
        const next = (state as { recall: unknown }).recall;
        if (next === "remembered" || next === "review") setRecall(next);
      }
    } catch { /* Browser storage is optional. */ }
  }, [user, item.document_id, item.id, item.artifact_type]);
  function recordRecall(value: "remembered" | "review") {
    setRecall(value);
    if (!user) return;
    try {
      window.localStorage.setItem(`edumind:flashcard:${user.id}:${item.document_id}:${item.id}`, JSON.stringify({ recall: value, updated_at: new Date().toISOString() }));
    } catch { /* Review still works in this tab without local storage. */ }
  }
  const content = item.payload;
  const warnings = reasonsForUser([...item.rejection_reasons, ...item.warnings]);
  // Only report missing scores that the backend actually returned.
  const metricLabels: Record<string, string> = {
    grounding: "Bám sát nguồn", completeness: "Đầy đủ cấu trúc", consistency: "Nhất quán",
    coverage: "Bao phủ khái niệm", uniqueness: "Không trùng lặp", format_validity: "Đúng định dạng",
  };
  const components = Object.entries(item.quality_components ?? {});
  const missingMetrics = components
    .filter(([, score]) => score == null)
    .map(([key]) => metricLabels[key] ?? key);
  return <article className="edm-learning-card overflow-hidden rounded-2xl border border-line bg-surface shadow-sm dark:border-slate-700 dark:bg-slate-900">
    <header className="edm-learning-card-header flex flex-wrap items-center justify-between gap-3 border-b border-line bg-surface-2/70 px-3.5 py-3 sm:px-4 dark:border-slate-700 dark:bg-slate-800/60">
      <div className="flex items-center gap-3"><span className="icon-tile h-10 w-10 rounded-xl"><UiIcon name={item.artifact_type === "flashcard" ? "bookmark" : item.artifact_type === "mindmap" ? "layers" : "file"} size={20}/></span><div><h3 className="text-base font-bold text-fg dark:text-slate-50">{labels[item.artifact_type] || "Học liệu"}</h3><p className="edm-learning-card-topic mt-0.5 text-xs text-muted dark:text-slate-300">{item.topic}</p></div></div>
      <span className={`rounded-full px-3 py-1.5 text-xs font-bold ${item.status === "accepted" ? "bg-emerald-100 text-success dark:bg-emerald-900/50 dark:text-emerald-200" : "bg-amber-100 text-amber-900 dark:bg-amber-900/50 dark:text-amber-100"}`}>{item.status === "accepted" ? "Đã qua kiểm tra" : "Cần kiểm tra thêm"}</span>
    </header>
    <div className="space-y-3.5 p-3.5 sm:p-4">
      {item.status !== "accepted" ? <div className="rounded-xl border border-warning/40 bg-warning-soft p-4 text-sm leading-7 text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100" role="status">
        <p className="font-semibold">Nội dung chưa sẵn sàng để sử dụng.</p>
        <p>Học liệu đã được tạo nhưng chưa hoàn tất hoặc chưa vượt Quality Gate. Chủ đề do OpenAI gợi ý không đảm bảo học liệu đạt kiểm định bằng chứng từ PDF.</p>
        {warnings.length > 0 && <ul className="mt-2 list-disc pl-5">{warnings.map((reason, i) => <li key={i}>{reason}</li>)}</ul>}
        <p className="mt-2 font-medium">Điểm chất lượng (DQS): {item.dqs == null ? "Chưa tính được" : `${(item.dqs * 100).toFixed(0)}%`}.</p>
        {missingMetrics.length > 0 && <p className="mt-1">Chưa đánh giá được: {missingMetrics.join(", ")}.</p>}
        {components.length > 0 && <details className="mt-3 text-xs">
          <summary className="cursor-pointer font-semibold">Chi tiết điểm kiểm định</summary>
          <ul className="mt-2 list-disc pl-5">{components.map(([key, score]) => (
            <li key={key}>{metricLabels[key] ?? key}: {typeof score === "number" ? `${(score * 100).toFixed(0)}%` : "Chưa đánh giá"}</li>
          ))}</ul>
        </details>}
      </div> : <>
        {content?.kind === "summary" && <SummaryContent data={content}/>}
        {content?.kind === "flashcard" && <div className="space-y-4">
          <div className="flex min-h-[160px] flex-col items-center justify-center rounded-2xl border border-primary/30 bg-gradient-to-br from-violet-50 to-white px-4 py-8 text-center dark:border-violet-500/30 dark:from-violet-950/50 dark:to-slate-900">
            <span className="mb-4 rounded-full bg-violet-100 px-3 py-1 text-xs font-bold text-primary dark:bg-violet-500/20 dark:text-violet-200">{flipped ? "Câu trả lời" : "Câu hỏi"}</span>
            <p className="max-w-xl text-base font-semibold leading-8 text-fg dark:text-slate-100">{readableSentence(flipped ? content.back : content.front)}</p>
          </div>
          <button type="button" className="btn-secondary mx-auto flex" onClick={() => setFlipped(!flipped)}><UiIcon name="refresh" size={17}/> Lật thẻ</button>
          <div className="flex flex-wrap justify-center gap-2"><button type="button" className={`rounded-xl border px-4 py-2 text-sm font-semibold ${recall === "review" ? "border-amber-400 bg-warning-soft text-amber-900" : "border-line text-fg dark:text-slate-200"}`} onClick={() => recordRecall("review")}>Chưa nhớ · Ôn lại</button><button type="button" className={`rounded-xl border px-4 py-2 text-sm font-semibold ${recall === "remembered" ? "border-emerald-400 bg-success-soft text-success" : "border-line text-fg dark:text-slate-200"}`} onClick={() => recordRecall("remembered")}>Đã nhớ</button></div>
          {recall && <p className="text-center text-xs text-muted dark:text-slate-400">{recall === "review" ? "Thẻ này cần xem lại." : "Đã đánh dấu ghi nhớ; nên tự ôn lại vào lần học sau."} Đánh dấu chỉ lưu trên thiết bị hiện tại, chưa đồng bộ BKT.</p>}
        </div>}
        {content?.kind === "mindmap" && <LearningMindmap content={content} documentId={item.document_id} artifactId={item.id}/>}
        {content?.kind === "flashcard" && flipped && <EvidenceButton target={{ documentId: item.document_id, artifactId: item.id, evidenceIds: content.evidence_ids }}/>}
        {item.mode === "fixture_test" && <p className="flex items-start gap-2 rounded-xl bg-surface-2 px-3 py-2.5 text-xs leading-6 text-fg dark:bg-slate-800 dark:text-slate-200"><UiIcon name="info" size={16} className="mt-0.5 shrink-0"/>Nội dung thử nghiệm. Hãy kiểm tra với PDF gốc trước khi sử dụng để học.</p>}
        {item.evidence_ids.length > 0 && <p className="text-xs text-muted dark:text-slate-400">Đã đối chiếu {item.evidence_ids.length} tham chiếu nguồn từ tài liệu.</p>}
      </>}
    </div>
  </article>;
}

export function DocumentLearning({ documentId, hasChunks, fixedKind }: { documentId: string; hasChunks: boolean; fixedKind?: "summary" | "flashcard" | "mindmap" }) {
  const { token, signOut } = useAuth();
  const [kind, setKind] = useState<ArtifactType>(fixedKind ?? "summary");
  const activeKind = fixedKind ?? kind;
  const [page, setPage] = useState(1);
  const pageSize = activeKind === "flashcard" ? 6 : activeKind === "mindmap" ? 2 : 4;
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("");
  const [topicOptions, setTopicOptions] = useState<string[]>([]);
  const [loadingTopics, setLoadingTopics] = useState(false);
  const [suggestingAI, setSuggestingAI] = useState(false);
  const [topicNote, setTopicNote] = useState("");
  const [items, setItems] = useState<LearningArtifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    try {
      setItems(await api.listLearning(token, documentId));
      setError(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(e instanceof Error ? e.message : "Không tải được học liệu.");
    }
  }, [token, documentId, signOut]);

  useEffect(() => { void load(); }, [load]);

  // A single fetch per document/token, not on each keystroke or React re-render.
  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    setTopicOptions([]);
    setTopic("");
    setQuery("");
    setTopicNote("");
    setLoadingTopics(true);
    void Promise.all([
      api.getDocument(token, documentId),
      api.getChunks(token, documentId),
      api.listLearning(token, documentId),
    ]).then(([info, chunks, artifacts]) => {
      if (cancelled) return;
      setTopicOptions(buildTopicSuggestions(info.original_filename, chunks, artifacts));
    }).catch((e: unknown) => {
      if (cancelled) return;
      if (e instanceof ApiError && e.status === 401) signOut();
      else setTopicNote("Chưa tải được gợi ý từ tài liệu. Bạn vẫn có thể nhập chủ đề thủ công.");
    }).finally(() => { if (!cancelled) setLoadingTopics(false); });
    return () => { cancelled = true; };
  }, [token, documentId, signOut]);

  function selectTopic(chosen: string) {
    setTopic(chosen);
    if (chosen.trim()) setQuery(topicQuestion(activeKind, chosen));
    setTopicNote("");
    setError(null);
  }

  async function suggestTopicsByAI() {
    if (!token || suggestingAI || busy || !hasChunks) return;
    if (!consent) {
      setError("Hãy đồng ý gửi đoạn trích PDF tới dịch vụ AI trước khi yêu cầu OpenAI gợi ý.");
      return;
    }
    setSuggestingAI(true);
    setError(null);
    setTopicNote("");
    try {
      // Existing /retrieval/answer endpoint: OpenAI, actual PDF passages,
      // source IDs checked in FastAPI; not an unverified client-side mock.
      const answer = await api.answerQuestion(token, documentId, aiTopicRequest());
      if (!answer.citations?.length) {
        setTopicNote("OpenAI không tìm được bằng chứng đủ rõ để đề xuất chủ đề. Hãy chọn từ các mục trong PDF.");
        return;
      }
      const suggestions = parseAiTopicSuggestions(answer.answer);
      if (!suggestions.length) {
        setTopicNote("OpenAI không trả danh sách chủ đề phù hợp. Bạn có thể dùng gợi ý có sẵn hoặc nhập thủ công.");
        return;
      }
      setTopicOptions((previous) => mergeTopicSuggestions(suggestions, previous));
      setTopicNote(`Đã thêm gợi ý OpenAI, dựa trên ${answer.citations.length} đoạn nguồn. Hãy chọn một chủ đề để học.`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(learningErrorMessage(e, "Không thể lấy gợi ý OpenAI. Bạn vẫn có thể chọn chủ đề từ PDF."));
    } finally {
      setSuggestingAI(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || busy || suggestingAI) return;
    if (!consent) {
      setError("Hãy xác nhận quyền sử dụng tài liệu và đồng ý xử lý AI trước khi tạo học liệu.");
      return;
    }
    const selectedTopic = topic.trim();
    const selectedQuery = query.trim();
    if (selectedTopic.length < 2 || selectedQuery.length < 2) {
      setError("Vui lòng chọn hoặc nhập chủ đề và một câu hỏi cụ thể từ PDF.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const artifact = await api.generateLearning(
        token, documentId, activeKind, selectedQuery, selectedTopic, consent,
      );
      setPage(1);
      await load();
      if (artifact.status !== "accepted") {
        setTopicNote("Học liệu đã tạo nhưng cần kiểm tra thêm bằng chứng PDF. Hãy xem nguyên nhân bên dưới.");
      } else {
        setTopicNote("Đã tạo học liệu và vượt qua kiểm tra chất lượng.");
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(learningErrorMessage(e, "Không tạo được học liệu."));
    } finally {
      setBusy(false);
    }
  }
  const filteredItems = items.filter(item => item.artifact_type === activeKind);
  const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const visibleItems = filteredItems.slice((safePage - 1) * pageSize, safePage * pageSize);
  return <section className="panel space-y-4" id="learning-document">
    <div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="sparkles" size={24}/></span><div><p className="section-eyebrow">Ôn tập dễ dàng hơn</p><h2 className="section-title mt-1">{fixedKind ? labels[fixedKind] : "Học liệu của bạn"}</h2><p className="mt-1 text-sm text-muted dark:text-slate-300">{fixedKind ? `Tạo và xem ${labels[fixedKind].toLowerCase()} cho tài liệu này.` : "Tạo bản tóm tắt, thẻ ghi nhớ hoặc sơ đồ từ tài liệu hiện tại."}</p></div></div>
    <form onSubmit={e => void submit(e)} className="edm-learning-form space-y-3.5 rounded-xl border border-line bg-surface-2/70 p-3 dark:border-slate-700 dark:bg-slate-800/50 sm:p-3.5">
      <div className={`grid gap-3 sm:grid-cols-3 ${fixedKind ? "hidden" : ""}`}>{(["summary", "flashcard", "mindmap"] as const).map(value => <button key={value} type="button" onClick={() => setKind(value)} aria-pressed={activeKind === value} data-selected={activeKind === value ? "true" : "false"} className={`edm-learning-tab flex items-center gap-3 rounded-xl border p-4 text-left text-sm font-bold transition ${activeKind === value ? "border-violet-500 bg-surface text-primary shadow-md dark:border-violet-400 dark:bg-violet-500/20 dark:text-violet-100" : "border-line bg-surface/70 text-fg hover:border-violet-300 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"}`}><UiIcon name={value === "summary" ? "file" : value === "flashcard" ? "bookmark" : "layers"} size={20}/>{labels[value]}</button>)}</div>
      <div className="space-y-3 rounded-xl border border-primary/20 bg-surface/70 p-3 dark:border-violet-500/20 dark:bg-slate-900/40">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label htmlFor="learning-suggestions" className="input-label m-0">Chủ đề gợi ý của bài</label>
          <button type="button" className="btn-secondary text-xs" disabled={!hasChunks || !token || busy || suggestingAI || loadingTopics || !consent} onClick={() => void suggestTopicsByAI()}>
            <UiIcon name="sparkles" size={16}/>{suggestingAI ? "Đang nhờ OpenAI..." : "AI đề xuất thêm"}
          </button>
        </div>
        <TopicPicker id="learning-suggestions" value={topic} options={topicOptions}
          placeholder={loadingTopics ? "Đang đọc đề mục PDF..." : topicOptions.length ? "Chọn một chủ đề từ tài liệu" : "Chưa có đề mục phù hợp — hãy nhập bên dưới"}
          disabled={!topicOptions.length || busy || suggestingAI} onChange={selectTopic}/>
        <p className="text-xs leading-6 text-muted dark:text-slate-300">Gợi ý mặc định lấy từ đề mục và nội dung PDF. Nhấn “AI đề xuất thêm” để OpenAI gợi ý dựa trên nguồn đã truy xuất (có thể phát sinh chi phí).</p>
        {topicNote && <p className="text-xs leading-6 text-primary dark:text-violet-200" role="status">{topicNote}</p>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="input-label" htmlFor="learning-topic">Chủ đề (có thể tự sửa)</label>
          <input id="learning-topic" className="input-field" value={topic} onChange={e => { const next = e.target.value; if (query === topicQuestion(activeKind, topic)) setQuery(next.trim() ? topicQuestion(activeKind, next) : ""); setTopic(next); }} placeholder="Ví dụ: Quan hệ giữa các lớp trong UML" required minLength={2} maxLength={200} disabled={busy}/>
        </div>
        <div>
          <label className="input-label" htmlFor="learning-query">Bạn muốn tìm hiểu điều gì?</label>
          <input id="learning-query" className="input-field" value={query} onChange={e => setQuery(e.target.value)} placeholder="Câu hỏi cụ thể bám sát PDF" required minLength={2} maxLength={500} disabled={busy}/>
        </div>
      </div>
      <label className="edm-learning-consent flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-surface p-3 text-xs leading-6 text-fg dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} className="mt-1 accent-violet-700"/><span>Tôi có quyền sử dụng tài liệu và đồng ý chia sẻ các đoạn trích cần thiết với dịch vụ AI bên ngoài <strong>nếu</strong> chức năng này được bật. Việc sử dụng có thể phát sinh chi phí.</span></label>
      <div className="flex flex-wrap gap-3"><button type="submit" className="btn-primary" disabled={!hasChunks || !token || busy || suggestingAI || !consent || !topic.trim() || !query.trim()}><UiIcon name="sparkles" size={18}/>{busy ? "Đang tạo học liệu..." : `Tạo ${labels[activeKind].toLowerCase()}`}</button><button type="button" className="btn-secondary" onClick={() => void load()} disabled={busy || suggestingAI}><UiIcon name="refresh" size={17}/> Làm mới</button></div>
    </form>
    {!hasChunks && <p className="text-sm text-warning dark:text-amber-300">Tài liệu cần xử lý xong trước khi tạo học liệu.</p>}
    {error && <p role="alert" className="rounded-xl bg-danger-soft p-4 text-sm text-danger dark:bg-rose-950/40 dark:text-rose-200">{error}</p>}
    <div className="space-y-4"><div className="flex flex-wrap items-center justify-between"><h3 className="font-bold text-fg dark:text-white">Học liệu đã tạo</h3><span className="text-sm text-muted dark:text-slate-400">{filteredItems.length} nội dung</span></div>
      {filteredItems.length === 0 ? <div className="empty-state"><UiIcon name="book" size={32} className="mx-auto text-violet-500"/><p className="mt-3 font-bold text-fg dark:text-slate-100">Chưa có học liệu</p><p className="mt-1 text-sm text-muted dark:text-slate-300">Chọn loại học liệu phía trên để bắt đầu.</p></div> : <div className="grid gap-3">{visibleItems.map(item => <LearningCard key={item.id} item={item}/>)}</div>}
      {totalPages > 1 && <nav className="mt-5 flex items-center justify-center gap-3" aria-label="Chuyển trang học liệu"><button className="btn-secondary" type="button" disabled={safePage <= 1} onClick={()=>setPage(p=>Math.max(1,p-1))}>Trang trước</button><span className="text-sm font-semibold text-fg dark:text-slate-200">Trang {safePage}/{totalPages}</span><button className="btn-secondary" type="button" disabled={safePage >= totalPages} onClick={()=>setPage(p=>Math.min(totalPages,p+1))}>Trang sau</button></nav>}
    </div>
  </section>;
}
