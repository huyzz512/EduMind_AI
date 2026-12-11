"use client";

import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useStudy } from "@/components/study-provider";
import { StudyDialog } from "@/components/study-dialog";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { api, ApiError } from "@/lib/api";
import type { CommunitySummary, CommunityDetail, CommunityGrade } from "@/lib/types";

export function CommunityLibrary() {
  const { token, signOut } = useAuth();
  const { preferences } = useStudy();
  const [items, setItems] = useState<CommunitySummary[]>([]);
  const [offset, setOffset] = useState(0), [next, setNext] = useState<number | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [loading, setLoading] = useState(true), [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!token) return;
    const request = new AbortController(); setLoading(true); setError("");
    void api.communityList(token, offset, preferences.lowBandwidth ? 4 : 12, request.signal).then(result => {
      if (request.signal.aborted) return; setItems(result.items); setNext(result.next_offset);
    }).catch(error => {
      if (request.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) signOut(); else setError(error.message || "Không tải được thư viện cộng đồng.");
    }).finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [token, offset, preferences.lowBandwidth, attempt, signOut]);
  return <section className="panel space-y-4" aria-label="Thư viện cộng đồng">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 className="section-title">Thư viện cộng đồng</h2><p className="mt-2 text-sm leading-6 text-muted">Bộ học liệu chỉ đọc được chủ sở hữu tự nguyện chia sẻ. PDF cá nhân không được công khai.</p></div><button type="button" className="btn-secondary text-xs" disabled={loading} onClick={() => setAttempt(value => value + 1)}>Làm mới</button></div>
    {error && <p role="alert" className="soft-note">{error}</p>}
    {loading ? <LoadingSkeleton label="Đang tải học liệu cộng đồng…"/> : <div className="edm-stagger grid gap-4 sm:grid-cols-2">{items.map(item => <article key={item.id} className="subtle-card space-y-3">
      <h3 className="break-words font-bold">{item.title}</h3><p className="text-xs text-muted">{item.flashcard_count} thẻ · {item.quiz_count} câu hỏi · {item.study_count} người đã học · {item.votes} bình chọn</p>
      <p className="text-xs font-semibold text-primary">Đã qua Quality Gate{item.verified_notes ? ` · ${item.verified_notes} ghi chú được xác minh` : " · Chưa có ghi chú xác minh của người duyệt"}</p>
      <button type="button" className="btn-primary text-xs" onClick={() => setActive(item.id)}>Bắt đầu học{item.is_owner ? " · Bộ của bạn" : ""}</button>
    </article>)}{!items.length && <p className="soft-note sm:col-span-2">Chưa có bộ học liệu hợp lệ trong trang này. Bạn có thể chia sẻ từ không gian học tài liệu của mình.</p>}</div>}
    <nav className="flex justify-center gap-3" aria-label="Phân trang cộng đồng"><button type="button" className="btn-secondary text-xs" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - (preferences.lowBandwidth ? 4 : 12)))}>Trang trước</button><button type="button" className="btn-secondary text-xs" disabled={next === null || loading} onClick={() => { if (next !== null) setOffset(next); }}>Trang sau</button></nav>
    {active && <SharedStudy key={active} id={active} onClose={() => { setActive(null); setAttempt(value => value + 1); }}/>}
  </section>;
}

function SharedStudy({ id, onClose }: { id: string; onClose: () => void }) {
  const { token, signOut } = useAuth();
  const [data, setData] = useState<CommunityDetail | null>(null);
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [index, setIndex] = useState(0), [flipped, setFlipped] = useState(false);
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [grade, setGrade] = useState<CommunityGrade | null>(null);
  const mutation = useRef<AbortController | null>(null);
  useEffect(() => () => mutation.current?.abort(), []);
  useEffect(() => {
    if (!token) return;
    const request = new AbortController(); setError("");
    void api.communityDetail(token, id, request.signal).then(result => { if (!request.signal.aborted) setData(result); }).catch(error => {
      if (request.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) signOut(); else setError(error.message);
    });
    return () => request.abort();
  }, [token, id, attempt, signOut]);
  const action = async (work: (signal: AbortSignal) => Promise<void>) => {
    if (!token || busy) return;
    const request = new AbortController(); mutation.current = request; setBusy(true); setError("");
    try { await work(request.signal); } catch (error) {
      if (request.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) signOut(); else setError(error instanceof Error ? error.message : "Thao tác chưa hoàn tất.");
    } finally { if (!request.signal.aborted) setBusy(false); }
  };
  const card = data?.flashcards[index];
  return <StudyDialog title={data?.title || "Học liệu cộng đồng"} onClose={onClose}>
    {error && <div role="alert" className="soft-note">{error}<button type="button" className="btn-secondary ml-2 text-xs" onClick={() => setAttempt(value => value + 1)}>Tải lại bộ học</button></div>}
    {!data ? !error && <LoadingSkeleton label="Đang mở bộ học…"/> : <>
      <p className="text-xs leading-6 text-muted">Bản chia sẻ chỉ đọc · {data.study_count} người đã học · {data.votes} bình chọn. Bài luyện cộng đồng không cập nhật BKT của tài liệu cá nhân.</p>
      {!data.is_owner && <button type="button" className="btn-secondary text-xs" aria-pressed={data.voted} disabled={busy} onClick={() => void action(async signal => { const result = await api.communityVote(token!, id, !data.voted, signal); if (!signal.aborted) setData(current => current ? { ...current, ...result } : current); })}>{data.voted ? "Đã bình chọn · Bỏ phiếu" : "Bình chọn hữu ích"}</button>}
      {card && <section className="space-y-3" aria-label="Thẻ cộng đồng"><button type="button" className="subtle-card min-h-48 w-full whitespace-pre-wrap text-center text-lg" onClick={() => { if (!flipped) setSeen(previous => new Set([...previous, card.id])); setFlipped(value => !value); }}>{flipped ? card.back : card.front}<span className="mt-4 block text-xs text-muted">{flipped ? "Mặt sau" : "Nhấn để lật thẻ"}</span></button>
        {flipped && card.notes.map((note, i) => <p className="soft-note" key={i}>Ghi chú đã xác minh: {note}</p>)}
        <div className="flex items-center justify-between gap-2"><button type="button" className="btn-secondary text-xs" disabled={!index} onClick={() => { setIndex(value => value - 1); setFlipped(false); }}>Trước</button><span className="text-xs">{index + 1}/{data.flashcards.length}</span><button type="button" className="btn-secondary text-xs" disabled={index === data.flashcards.length - 1} onClick={() => { setIndex(value => value + 1); setFlipped(false); }}>Tiếp</button></div>
        <button type="button" className="btn-primary text-xs" disabled={busy || data.studied || data.is_owner || seen.size < data.flashcards.length} onClick={() => void action(async signal => { const result = await api.communityStudy(token!, id, signal); if (!signal.aborted) setData(current => current ? { ...current, ...result } : current); })}>{data.studied ? "Đã ghi nhận lượt học" : `Hoàn tất ôn thẻ (${seen.size}/${data.flashcards.length})`}</button>
      </section>}
      {!!data.questions.length && <form className="space-y-4" onSubmit={event => { event.preventDefault(); void action(async signal => { const result = await api.communityQuiz(token!, id, data.questions.map(question => ({ item_id: question.id, selected_option_id: answers[question.id] })), signal); if (!signal.aborted) { setGrade(result); setData(current => current ? { ...current, studied: true } : current); } }); }}>
        {data.questions.map((question, i) => <fieldset disabled={!!grade || busy} key={question.id} className="subtle-card space-y-3"><legend className="px-2 text-sm font-bold">{i + 1}. {question.question_text}</legend>{question.options.map(option => <label key={option.option_id} className="flex min-h-11 items-start gap-2 text-sm"><input type="radio" name={question.id} value={option.option_id} required checked={answers[question.id] === option.option_id} onChange={() => setAnswers(previous => ({ ...previous, [question.id]: option.option_id }))}/>{option.text}</label>)}</fieldset>)}
        {!grade && <button type="submit" className="btn-primary" disabled={busy || Object.keys(answers).length !== data.questions.length}>Nộp bài cộng đồng</button>}
      </form>}
      {grade && <section className="soft-note space-y-3" aria-label="Kết quả Quiz cộng đồng"><strong>Kết quả: {grade.score_percent}%</strong>{grade.answers.map(answer => <div key={answer.id}><p className="font-semibold">{answer.is_correct ? "Đúng" : "Chưa đúng"} · Đáp án: {data.questions.find(question => question.id === answer.id)?.options.find(option => option.option_id === answer.correct_option_id)?.text}</p><p>{answer.explanation}</p></div>)}</section>}
    </>}
  </StudyDialog>;
}
