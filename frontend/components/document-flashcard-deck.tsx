"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { buildTopicSuggestions, cleanTopic, learningErrorMessage } from "@/lib/topic-suggestions";
import type { FlashcardPayload, LearningArtifact } from "@/lib/types";

const INITIAL_DECK_SIZE = 10;
const ADDITIONAL_CARDS_PER_BATCH = 5;
// One manual batch can send at most 12 individual generation requests. Each may cost money.
const MAX_ATTEMPTS_PER_BATCH = 12;
type RecallStatus = "remembered" | "review";
type Filter = "all" | "review" | "remembered";
type StudyCard = { id: string; artifact: LearningArtifact; payload: FlashcardPayload };

function Star({ filled }: { filled: boolean }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" fill={filled ? "currentColor" : "none"}>
    <path d="m12 2.8 2.8 5.7 6.3.9-4.55 4.45 1.08 6.28L12 17.15l-5.63 2.98 1.08-6.28L2.9 9.4l6.3-.9L12 2.8Z" />
  </svg>;
}

function signature(front: string, back: string): string {
  return `${front.trim().toLocaleLowerCase("vi-VN")}\n${back.trim().toLocaleLowerCase("vi-VN")}`;
}

/** Preserve only cards accepted by the server-side Quality Gate; don't fabricate a deck. */
function acceptedCards(rows: LearningArtifact[]): StudyCard[] {
  const seen = new Set<string>();
  return rows
    .filter(item => item.artifact_type === "flashcard" && item.status === "accepted" && item.payload?.kind === "flashcard")
    .sort((a, b) => a.created_at.localeCompare(b.created_at))
    .flatMap(item => {
      const payload = item.payload;
      if (!payload || payload.kind !== "flashcard" || !payload.front.trim() || !payload.back.trim()) return [];
      const key = signature(payload.front, payload.back);
      if (seen.has(key)) return [];
      seen.add(key);
      return [{ id: item.id, artifact: item, payload }];
    });
}

function shuffleIds(ids: string[]): string[] {
  const next = [...ids];
  for (let i = next.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [next[i], next[j]] = [next[j], next[i]];
  }
  return next;
}

/** Quizlet-inspired layout; all card content still comes from verified PDF generation. */
export function DocumentFlashcardDeck({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token, user, signOut } = useAuth();
  const [artifacts, setArtifacts] = useState<LearningArtifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [showGenerator, setShowGenerator] = useState(false);
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [progress, setProgress] = useState({ attempted: 0, limit: 0, accepted: 0 });
  const [marks, setMarks] = useState<Record<string, RecallStatus>>({});
  const [filter, setFilter] = useState<Filter>("all");
  const [shuffleOrder, setShuffleOrder] = useState<string[] | null>(null);
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const stopRef = useRef(false);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      const latest = await api.listLearning(token, documentId);
      setArtifacts(latest);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) signOut();
      else setError(learningErrorMessage(caught, "Không tải được bộ thẻ ghi nhớ."));
    } finally {
      setLoading(false);
    }
  }, [token, documentId, signOut]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => () => { stopRef.current = true; }, []); // Stop future paid calls on unmount.
  const storageKey = user?.id ? `edumind:flashcard-deck:${user.id}:${documentId}:v1` : null;
  useEffect(() => {
    setMarks({});
    if (!storageKey) return;
    try {
      const value: unknown = JSON.parse(window.localStorage.getItem(storageKey) ?? "null");
      if (value && typeof value === "object" && !Array.isArray(value)) {
        const records = Object.entries(value).filter(([, status]) => status === "review" || status === "remembered");
        setMarks(Object.fromEntries(records) as Record<string, RecallStatus>);
      }
    } catch { /* Storage may be unavailable; card study still works. */ }
  }, [storageKey]);

  const cards = useMemo(() => acceptedCards(artifacts), [artifacts]);
  const pending = artifacts.filter(item => item.artifact_type === "flashcard" && item.status !== "accepted").length;
  const counts = {
    remembered: cards.filter(card => marks[card.id] === "remembered").length,
    review: cards.filter(card => marks[card.id] !== "remembered").length,
  };
  const shown = useMemo(() => {
    const subset = cards.filter(card => filter === "all" || (filter === "remembered" ? marks[card.id] === "remembered" : marks[card.id] !== "remembered"));
    if (!shuffleOrder) return subset;
    const ranks = new Map(shuffleOrder.map((id, i) => [id, i]));
    return [...subset].sort((a, b) => (ranks.get(a.id) ?? Number.MAX_SAFE_INTEGER) - (ranks.get(b.id) ?? Number.MAX_SAFE_INTEGER));
  }, [cards, filter, marks, shuffleOrder]);
  const safeIndex = Math.min(index, Math.max(0, shown.length - 1));
  const activeCard = shown[safeIndex] ?? null;
  const remembered = activeCard ? marks[activeCard.id] === "remembered" : false;

  function saveMark(id: string, next: RecallStatus) {
    if (filter !== "all") { setIndex(0); setFlipped(false); }
    setMarks(current => {
      const updated = { ...current, [id]: next };
      if (storageKey) {
        try { window.localStorage.setItem(storageKey, JSON.stringify(updated)); }
        catch { /* Don't interrupt study when storage is blocked. */ }
      }
      return updated;
    });
  }
  function move(delta: number) {
    if (!shown.length) return;
    setIndex(current => (Math.min(current, shown.length - 1) + delta + shown.length) % shown.length);
    setFlipped(false);
  }
  function chooseFilter(next: Filter) {
    setFilter(next); setIndex(0); setFlipped(false);
  }

  async function generateDeck() {
    if (!token || busy || !hasChunks) return;
    if (!consent) {
      setError("Cần xác nhận quyền sử dụng PDF và đồng ý gửi đoạn nguồn tới dịch vụ OpenAI trước khi tạo thẻ.");
      return;
    }
    setBusy(true);
    stopRef.current = false;
    setError(null);
    setNotice(null);
    let attempts = 0;
    let newCards = 0;
    let noGrowth = 0;
    const signatures = new Set(cards.map(card => signature(card.payload.front, card.payload.back)));
    // First fill a study-ready deck of 10. Afterwards, let the learner add a
    // small batch at a time instead of hiding the creation control forever.
    const remainingForInitialDeck = Math.max(0, INITIAL_DECK_SIZE - signatures.size);
    const requestedCards = remainingForInitialDeck || ADDITIONAL_CARDS_PER_BATCH;
    const limit = Math.min(MAX_ATTEMPTS_PER_BATCH, requestedCards + 2);
    setProgress({ attempted: 0, limit, accepted: 0 });

    try {
      // The PDF supplies topics internally. The learner doesn't need a topic picker.
      const [doc, chunks] = await Promise.all([
        api.getDocument(token, documentId), api.getChunks(token, documentId),
      ]);
      if (!chunks.length) {
        setError("PDF chưa có nội dung để AI trích xuất thẻ. Hãy xử lý hoặc lập chỉ mục tài liệu trước.");
        return;
      }
      const filename = cleanTopic(doc.original_filename).slice(0, 120) || "Tài liệu đang học";
      const topics = buildTopicSuggestions(doc.original_filename, chunks, artifacts);
      if (!topics.length) topics.push(filename);
      while (attempts < limit && newCards < requestedCards && !stopRef.current) {
        const topic = topics[attempts % topics.length].slice(0, 200);
        // Each request yields ONE AI-generated flashcard in the current backend contract.
        const query = `Dựa duy nhất vào PDF, tạo một thẻ hỏi đáp ngắn, rõ nghĩa, có bằng chứng về ${topic}; mỗi lượt chọn một kiến thức khác trong tài liệu (lượt ${attempts + 1}).`;
        attempts++;
        setProgress({ attempted: attempts, limit, accepted: newCards });
        try {
          const result = await api.generateLearning(token, documentId, "flashcard", query, topic, true, attempts - 1);
          if (result.status === "accepted" && result.payload?.kind === "flashcard") {
            const next = signature(result.payload.front, result.payload.back);
            if (!signatures.has(next)) { signatures.add(next); newCards++; noGrowth = 0; }
            else noGrowth++;
          } else {
            // Don't approve needs_review/rejected content on the client.
            noGrowth++;
          }
        } catch (caught) {
          if (caught instanceof ApiError && caught.status === 401) { signOut(); break; }
          if (caught instanceof ApiError && (caught.status === 409 || caught.status === 422)) {
            setError(learningErrorMessage(caught, "AI chưa tạo được thẻ đủ điều kiện từ PDF."));
            break;
          }
          setError(learningErrorMessage(caught, "Lượt tạo thẻ bị gián đoạn. Các thẻ đã lưu vẫn được giữ lại."));
          break;
        }
        setProgress({ attempted: attempts, limit, accepted: newCards });
        if (noGrowth >= 3) {
          setNotice("Nhiều lượt liên tiếp không có thẻ mới đạt kiểm định; đã dừng để hạn chế chi phí.");
          break;
        }
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) signOut();
      else setError(learningErrorMessage(caught, "Không đọc được nội dung PDF để tạo thẻ."));
    } finally {
      setBusy(false);
      setNotice(previous => previous ?? (stopRef.current
        ? "Đã dừng sau lượt gọi AI hiện tại. Thẻ đạt kiểm định vẫn được lưu."
        : `Đã có thêm ${newCards} thẻ mới đạt kiểm định. Nếu thiếu thẻ, hãy kiểm tra chất lượng nguồn PDF.`));
      await refresh();
    }
  }

  return <section className="panel space-y-5" aria-label="Bộ thẻ ghi nhớ AI">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p className="section-eyebrow">Luyện nhớ từ tài liệu</p>
        <h2 className="section-title mt-1">Thẻ ghi nhớ AI</h2>
        <p className="mt-1 text-sm leading-6 text-muted">Thẻ được trích xuất từ PDF và chỉ hiển thị khi vượt Quality Gate. Không cần chọn chủ đề.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {hasChunks && <button type="button" className="btn-primary min-h-11" onClick={() => { setShowGenerator(value => !value); setError(null); setNotice(null); }} disabled={busy || loading} aria-expanded={showGenerator} aria-controls="flashcard-generator">
          <UiIcon name="sparkles" size={17}/> {showGenerator ? "Ẩn phần tạo thẻ" : cards.length ? "Tạo thêm thẻ" : "Tạo bộ thẻ"}
        </button>}
        <button type="button" className="btn-secondary min-h-11" onClick={() => void refresh()} disabled={busy || loading}>
          <UiIcon name="refresh" size={17}/> Làm mới
        </button>
      </div>
    </div>

    {loading ? <div className="min-h-[300px] animate-pulse rounded-3xl border border-line bg-surface-2" role="status" aria-label="Đang tải thẻ"/> : <>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded-full bg-primary-soft px-3 py-1.5 font-semibold text-primary">{cards.length} thẻ đạt kiểm định</span>
        <span className="rounded-full bg-success-soft px-3 py-1.5 font-semibold text-success">Đã nhớ {counts.remembered}</span>
        <span className="rounded-full bg-warning-soft px-3 py-1.5 font-semibold text-warning">Cần ôn {counts.review}</span>
        {pending > 0 && <span className="text-xs text-muted">{pending} học liệu cần kiểm tra, không được đưa vào bộ thẻ.</span>}
      </div>
      {cards.length > 0 && <>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Lọc thẻ học">
          {([{ value: "all", label: "Tất cả" }, { value: "review", label: "Chưa nhớ" }, { value: "remembered", label: "Đã nhớ" }] as const).map(option => (
            <button key={option.value} type="button" onClick={() => chooseFilter(option.value)} aria-pressed={filter === option.value}
              className={`min-h-11 rounded-full border px-4 py-2 text-sm font-semibold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${filter === option.value ? "border-primary bg-primary-soft text-primary" : "border-line bg-surface text-fg hover:bg-surface-2"}`}>
              {option.label}
            </button>
          ))}
          <button type="button" className="btn-secondary ml-auto min-h-11" onClick={() => { setShuffleOrder(shuffleIds(cards.map(card => card.id))); setIndex(0); setFlipped(false); }}>
            <UiIcon name="refresh" size={16}/> Xáo trộn
          </button>
        </div>
        {activeCard ? <div className="mx-auto w-full max-w-4xl space-y-4" onKeyDown={event => {
          if (event.key === "ArrowLeft") { event.preventDefault(); move(-1); }
          if (event.key === "ArrowRight") { event.preventDefault(); move(1); }
        }}>
          <div className="relative overflow-hidden rounded-[22px] border border-line bg-surface shadow-lg shadow-slate-950/5 dark:shadow-none">
            <div className="absolute left-4 top-4 z-10">
              <span className="rounded-full bg-surface-2/95 px-3 py-1.5 text-xs font-bold text-muted">{flipped ? "Mặt sau · Đáp án" : "Mặt trước · Câu hỏi"}</span>
            </div>
            <button type="button" aria-label={remembered ? "Bỏ đánh dấu đã nhớ" : "Đánh dấu đã nhớ"} title={remembered ? "Đã nhớ — nhấn để bỏ sao" : "Đánh dấu đã nhớ"} aria-pressed={remembered}
              className={`absolute right-4 top-3 z-10 grid h-11 w-11 place-items-center rounded-full transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary ${remembered ? "bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300" : "bg-surface-2 text-muted hover:text-amber-600"}`}
              onClick={() => saveMark(activeCard.id, remembered ? "review" : "remembered")}><Star filled={remembered}/></button>
            <button type="button" onClick={() => setFlipped(value => !value)} aria-label={flipped ? "Lật về câu hỏi" : "Lật xem câu trả lời"}
              className="flex min-h-[320px] w-full flex-col items-center justify-center px-7 pb-14 pt-20 text-center transition-colors hover:bg-surface-2/40 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-primary sm:min-h-[420px] sm:px-14">
              <span className="max-w-[70ch] whitespace-pre-line break-words text-xl font-medium leading-[1.75] text-fg sm:text-3xl sm:leading-[1.65]">{flipped ? activeCard.payload.back : activeCard.payload.front}</span>
              <span className="absolute bottom-5 text-xs text-muted">Nhấn vào thẻ để {flipped ? "xem lại câu hỏi" : "lật xem đáp án"}</span>
            </button>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-4">
            <button className="grid h-11 w-11 place-items-center rounded-full border border-line bg-surface text-fg hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary" type="button" onClick={() => move(-1)} aria-label="Thẻ trước"><UiIcon name="arrow-left" size={20}/></button>
            <span className="min-w-[72px] text-center text-sm font-semibold tabular-nums text-fg">{safeIndex + 1} / {shown.length}</span>
            <button className="grid h-11 w-11 place-items-center rounded-full border border-primary bg-primary-soft text-primary hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary" type="button" onClick={() => move(1)} aria-label="Thẻ tiếp theo"><UiIcon name="arrow-right" size={20}/></button>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label="Tiến độ xem thẻ" aria-valuemin={0} aria-valuemax={shown.length} aria-valuenow={safeIndex + 1}>
            <div className="h-full rounded-full bg-primary transition-[width] motion-reduce:transition-none" style={{ width: `${(safeIndex + 1) / shown.length * 100}%` }}/>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-2">
            <button type="button" className="btn-secondary min-h-11" onClick={() => saveMark(activeCard.id, "review")}><UiIcon name="refresh" size={16}/> Chưa nhớ · Ôn lại</button>
            <button type="button" className="btn-primary min-h-11" onClick={() => saveMark(activeCard.id, "remembered")}><Star filled={remembered}/> Đã nhớ</button>
          </div>
          <p className="text-center text-xs leading-6 text-muted">Dấu sao chỉ lưu trên thiết bị này; chưa đồng bộ với điểm BKT. Thẻ có {activeCard.artifact.evidence_ids.length} tham chiếu PDF.</p>
        </div> : <div className="rounded-2xl border border-dashed border-line bg-surface-2 p-8 text-center text-sm text-muted" role="status">
          Không có thẻ trong bộ lọc này. Chọn “Tất cả” để tiếp tục.
        </div>}
      </>}
      {cards.length === 0 && <div className="rounded-3xl border border-dashed border-line bg-surface-2 px-5 py-12 text-center">
        <UiIcon name="book" size={36} className="mx-auto text-primary"/>
        <p className="mt-3 text-lg font-bold text-fg">Chưa có thẻ AI đạt kiểm định</p>
        <p className="mx-auto mt-2 max-w-lg text-sm leading-7 text-muted">Có thể tạo bộ thẻ trực tiếp từ PDF mà không phải nhập chủ đề. Mỗi thẻ được AI tạo và Backend kiểm chứng nguồn trước khi hiển thị.</p>
      </div>}
    </>}

    {hasChunks && showGenerator && <div id="flashcard-generator" className="rounded-2xl border border-line bg-surface-2 p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><p className="font-semibold text-fg">{cards.length ? "Bổ sung thẻ từ PDF" : "Tạo bộ thẻ tự động"}</p><p className="mt-1 text-sm leading-6 text-muted">AI tự lấy các đề mục và đoạn nguồn PDF; không cần chọn chủ đề. {cards.length < INITIAL_DECK_SIZE ? `Mục tiêu đủ ${INITIAL_DECK_SIZE} thẻ đầu tiên` : `Mỗi lần bổ sung tối đa ${ADDITIONAL_CARDS_PER_BATCH} thẻ mới`}, chỉ tính thẻ đã được kiểm định.</p></div>
        <span className="rounded-full border border-line bg-surface px-3 py-1.5 text-xs font-semibold text-muted">Có thể phát sinh chi phí OpenAI</span>
      </div>
      <label className="mt-4 flex cursor-pointer items-start gap-3 text-sm leading-6 text-fg">
        <input type="checkbox" className="mt-1.5 h-4 w-4 shrink-0 accent-violet-700" checked={consent} onChange={event => setConsent(event.target.checked)} disabled={busy}/>
        <span>Tôi có quyền sử dụng PDF và đồng ý gửi đoạn trích cần thiết đến AI bên ngoài để tạo tối đa {MAX_ATTEMPTS_PER_BATCH} lượt thẻ. Tôi hiểu có thể phát sinh chi phí.</span>
      </label>
      <div className="mt-4 flex flex-wrap gap-3">
        <button className="btn-primary min-h-11" type="button" disabled={!consent || busy || loading || !token} onClick={() => void generateDeck()}><UiIcon name="sparkles" size={18}/>{busy ? `Đang tạo ${progress.attempted}/${progress.limit} lượt...` : cards.length ? `Tạo thêm tối đa ${cards.length < INITIAL_DECK_SIZE ? INITIAL_DECK_SIZE - cards.length : ADDITIONAL_CARDS_PER_BATCH} thẻ AI` : `Tạo tối đa ${INITIAL_DECK_SIZE} thẻ AI`}</button>
        {busy && <button type="button" className="btn-secondary min-h-11" onClick={() => { stopRef.current = true; }}>Dừng sau lượt hiện tại</button>}
      </div>
      {busy && <p className="mt-3 text-sm text-muted" role="status">Đã thực hiện {progress.attempted}/{progress.limit} lượt tạo; có thêm {progress.accepted} thẻ đạt kiểm định. Có thể mất thời gian vì mỗi lượt gọi OpenAI tạo một thẻ.</p>}
    </div>}
    {!hasChunks && !loading && <p className="rounded-xl border border-warning/30 bg-warning-soft p-4 text-sm text-warning" role="status">PDF chưa được xử lý thành đoạn nguồn. Hoàn tất xử lý tài liệu trước khi tạo Flashcard.</p>}
    {notice && <p className="rounded-xl border border-line bg-surface-2 p-3 text-sm text-fg" role="status">{notice}</p>}
    {error && <p className="rounded-xl border border-danger/30 bg-danger-soft p-3 text-sm leading-6 text-danger" role="alert">{error}</p>}
  </section>;
}
