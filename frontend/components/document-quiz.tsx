"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { api, ApiError } from "@/lib/api";
import { UiIcon } from "@/components/ui-icon";
import { conceptLabelsFromArtifacts } from "@/lib/mindmap-display";
import { formatDateTime, formatPercent, masteryLevelLabel, quizStatusLabel, readableConceptLabel, reasonsForUser } from "@/lib/vi-labels";
import type { QuizHistory, QuizResult, QuizSession, MasteryRecord, QuizRecommendation } from "@/lib/types";

/** Bước 9: nguồn MCQ phải accepted từ Quality Gate; không sinh câu hỏi giả ở Frontend. */
export function DocumentQuiz({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token, signOut } = useAuth();
  const [count, setCount] = useState(5);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const [history, setHistory] = useState<QuizHistory[]>([]);
  const [mastery, setMastery] = useState<MasteryRecord[]>([]);
  const [conceptNames, setConceptNames] = useState<Record<string, string>>({});
  const [recommendation, setRecommendation] = useState<QuizRecommendation | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [consent, setConsent] = useState(false);

  const loadStats = useCallback(async () => {
    if (!token) return;
    try {
      const [h, m] = await Promise.all([api.quizHistory(token), api.myMastery(token)]);
      setHistory(h.filter(row => row.document_id === documentId));
      setMastery(m);
      // Mindmap accepted có thể cung cấp tên thật của khái niệm.
      // Nếu chưa có, giao diện đánh số thay vì lộ mã concept nội bộ.
      try { setConceptNames(conceptLabelsFromArtifacts(await api.listLearning(token, documentId))); }
      catch { setConceptNames({}); }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
    }
  }, [token, documentId, signOut]);
  useEffect(() => { void loadStats(); }, [loadStats]);

  async function action(operation: () => Promise<void>) {
    if (!token) return;
    setLoading(true); setError("");setMessage("");
    try { await operation(); }
    catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(e instanceof Error ? e.message : "Có lỗi khi xử lý Quiz.");
    } finally { setLoading(false); }
  }

  const generate = () => action(async () => {
    if (!token) return;
    const artifact = await api.generateLearning(token, documentId, "mcq", "Tạo câu trắc nghiệm từ kiến thức có nguồn", "Ôn tập PDF", consent);
    setMessage(artifact.status === "accepted"
      ? "Đã tạo câu hỏi ôn tập. Bạn có thể bắt đầu bài luyện tập."
      : `Câu hỏi cần xem lại: ${reasonsForUser(artifact.rejection_reasons).join("; ") || "Chưa đạt kiểm tra chất lượng."}`);
  });

  const start = () => action(async () => {
    if (!token) return;
    const next = await api.startQuiz(token, documentId, count);
    setSession(next); setResult(null);setAnswers({});
    if (next.selection_status === "insufficient_pool") {
      setMessage(`Hiện có ${next.total_questions} câu phù hợp. Bạn có thể tạo thêm câu hỏi từ nội dung khác.`);
    }
  });

  const showRecommendation = () => action(async () => {
    if (!token) return;
    setRecommendation(await api.quizRecommendation(token, documentId, count));
  });

  const submit = () => action(async () => {
    if (!token || !session) return;
    const payload = session.questions.map(q => ({ item_id: q.item_id, selected_option_id: answers[q.item_id] }));
    if (payload.some(a => !a.selected_option_id)) {
      setError("Hãy chọn một đáp án cho mỗi câu trước khi nộp bài.");return;
    }
    const graded = await api.submitQuiz(token, session.id, payload);
    setResult(graded);
    setSession({ ...session, status: "submitted" });
    await loadStats();
  });

  return (
    <section className="panel space-y-4">
      <div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="graduation" size={24}/></span><div><p className="section-eyebrow">Thử sức với kiến thức</p><h2 className="section-title mt-1">Luyện tập trắc nghiệm</h2><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Làm bài, xem đáp án và khám phá những chủ đề cần ôn thêm.</p></div></div>
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-700 dark:bg-slate-800/60 sm:p-5">
        <label className="text-sm font-semibold text-slate-700 dark:text-slate-200" htmlFor="quiz-count">Số câu luyện tập</label>
        <input id="quiz-count" type="number" min={1} max={20} value={count}
          onChange={e => setCount(Math.min(20, Math.max(1, Number(e.target.value)||1)))}
          className="w-20 rounded-xl border border-slate-200 bg-white p-3 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-white" />
        <button type="button" className="btn-secondary text-sm" disabled={loading || !hasChunks} onClick={() => void generate()}><UiIcon name="sparkles" size={17}/> Tạo câu hỏi</button>
        <button type="button" className="btn-primary text-sm" disabled={loading || !hasChunks} onClick={() => void start()}><UiIcon name="play" size={17}/> Bắt đầu làm bài</button>
        <button type="button" className="btn-secondary text-sm" disabled={loading || !hasChunks} onClick={() => void showRecommendation()}><UiIcon name="lightbulb" size={17}/> Gợi ý ôn tập</button>
      </div>
      <label className="flex items-center gap-2 text-xs leading-6 text-slate-700 dark:text-slate-200">
        <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />
        Tôi đồng ý gửi những đoạn trích cần thiết tới dịch vụ AI bên ngoài nếu tính năng này được bật.
      </label>
      {recommendation && <div className="rounded-2xl border border-violet-200 bg-violet-50/70 p-5 text-sm leading-7 text-slate-800 dark:border-violet-500/30 dark:bg-violet-500/10 dark:text-slate-100">
        <strong className="text-violet-900 dark:text-violet-200">Gợi ý câu hỏi tiếp theo:</strong> {recommendation.selected_question_ids.length} câu đủ điều kiện
        <p className="mt-1">Mục tiêu: yếu {recommendation.requested_counts.weak}, trung bình {recommendation.requested_counts.medium}, khá {recommendation.requested_counts.strong}.</p>
        <p>Thực tế: yếu {recommendation.actual_counts.weak}, trung bình {recommendation.actual_counts.medium}, khá {recommendation.actual_counts.strong}.</p>
        {recommendation.fallback_reasons.length>0 && <p className="mt-2 text-amber-900 dark:text-amber-200">Lưu ý: {reasonsForUser(recommendation.fallback_reasons).join("; ")}</p>}
      </div>}
      {loading && <p role="status" className="text-sm text-violet-700 dark:text-violet-300">Đang xử lý...</p>}
      {message && <p className="rounded-lg bg-violet-50 p-3 text-sm text-violet-900 dark:bg-violet-500/15 dark:text-violet-100">{message}</p>}
      {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{error}</p>}
      {session && <div className="space-y-5 border-t border-slate-100 pt-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-lg font-bold text-navy">Bài luyện tập</h3><span className="rounded-full bg-violet-50 px-3 py-1.5 text-xs font-bold text-violet-700">{session.total_questions} câu hỏi</span></div>
        {session.questions.map(q => (
          <fieldset key={q.item_id} disabled={session.status === "submitted"} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
            <legend className="px-2 text-base font-bold leading-7 text-navy">Câu {q.position}: {q.question_text}</legend>
            {q.options.map(o => (
              <label key={o.option_id} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm leading-6 transition ${answers[q.item_id]===o.option_id ? "border-violet-400 bg-violet-50 text-violet-900 dark:border-violet-400 dark:bg-violet-500/20 dark:text-violet-100" : "border-slate-100 bg-slate-50/70 text-slate-700 hover:border-violet-200 hover:bg-white dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"}`}>
                <input type="radio" name={q.item_id} value={o.option_id} className="mt-1 accent-violet-700" checked={answers[q.item_id]===o.option_id}
                  onChange={() => setAnswers(prev=>({...prev,[q.item_id]:o.option_id}))} />
                <span>{o.option_id}. {o.text}</span>
              </label>
            ))}
          </fieldset>
        ))}
        {session.status === "in_progress" && <button type="button" disabled={loading} onClick={() => void submit()} className="btn-primary">Nộp bài và chấm điểm</button>}
      </div>}
      {result && <section aria-label="Kết quả" className="space-y-4 rounded-3xl border border-violet-200 bg-gradient-to-br from-violet-50 to-white p-5 dark:border-violet-500/30 dark:from-violet-950/30 dark:to-slate-900 sm:p-6">
        <p className="section-eyebrow">Kết quả của bạn</p><div className="flex flex-wrap items-center gap-4"><strong className="text-4xl font-bold text-violet-700 dark:text-violet-300">{result.score_percent}%</strong><div><h3 className="font-bold text-navy">Bạn làm đúng {result.correct_count}/{result.total_questions} câu</h3><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Xem đáp án và lời giải chi tiết bên dưới.</p></div></div>
        {result.answers.map(a => <div key={a.item_id} className="rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100">
          <p><strong>{a.is_correct ? "Đúng" : "Sai"}.</strong> Đã chọn: {a.selected_option_id}; đáp án đúng: {a.correct_option_id}</p>
          <p className="mt-1">{a.explanation}</p>
          <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">{readableConceptLabel(a.concept_id, result.answers.findIndex(x => x.item_id === a.item_id), conceptNames)} · Mức nắm vững ước lượng: {formatPercent(a.mastery_next)}</p>
          {a.evidence_ids.length > 0 && <details className="mt-2 text-xs text-slate-500 dark:text-slate-400"><summary className="cursor-pointer">Xem nguồn tham khảo</summary><p className="mt-1">Đã đối chiếu {a.evidence_ids.length} tham chiếu nguồn.</p></details>}
        </div>)}
      </section>}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h3 className="font-bold text-navy">Lịch sử làm bài</h3>
          {history.length === 0 ? <p className="mt-2 text-sm text-slate-500 dark:text-slate-300">Chưa có phiên Quiz.</p> :
            history.map(h => <p key={h.id} className="mt-2 rounded-xl bg-slate-50 p-3 text-sm leading-7 text-slate-700 dark:bg-slate-800 dark:text-slate-200">{formatDateTime(h.submitted_at || h.created_at)} · {quizStatusLabel(h.status)} · {h.correct_count === null ? `Tổng ${h.total_questions} câu` : `${h.correct_count}/${h.total_questions} câu đúng`}</p>)}
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h3 className="font-bold text-navy">Tiến độ ghi nhớ</h3>
          {mastery.length === 0 ? <p className="mt-2 text-sm text-slate-500 dark:text-slate-300">Chưa có dữ liệu ôn tập.</p> :
            mastery.map((m, i) => <div key={m.concept_id} className="mt-3 rounded-xl bg-slate-50 p-3 dark:bg-slate-800"><div className="flex items-center justify-between gap-3 text-sm text-slate-800 dark:text-slate-100"><span className="min-w-0 font-medium">{readableConceptLabel(m.concept_id, i, conceptNames)}</span><span className="shrink-0 font-semibold text-violet-700 dark:text-violet-300">{formatPercent(m.mastery)}</span></div><p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{masteryLevelLabel(m.mastery_category)}</p><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700"><div className="h-full rounded-full bg-violet-600" style={{width: `${Math.round(Math.max(0, Math.min(1, m.mastery)) * 100)}%`}}/></div></div>)}
        </div>
      </div>
    </section>
  );
}
