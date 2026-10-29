"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { api, ApiError } from "@/lib/api";
import { UiIcon } from "@/components/ui-icon";
import { conceptLabelsFromArtifacts } from "@/lib/mindmap-display";
import { aiTopicRequest, buildTopicSuggestions, mergeTopicSuggestions, parseAiTopicSuggestions, topicQuestion, learningErrorMessage } from "@/lib/topic-suggestions";
import { formatDateTime, formatPercent, masteryLevelLabel, quizStatusLabel, readableConceptLabel, reasonsForUser } from "@/lib/vi-labels";
import type { QuizHistory, QuizResult, QuizSession, MasteryRecord, QuizRecommendation } from "@/lib/types";

/** Bước 9: nguồn MCQ phải accepted từ Quality Gate; không sinh câu hỏi giả ở Frontend. */
export function DocumentQuiz({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const { token, user, signOut } = useAuth();
  const [count, setCount] = useState(5);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const [history, setHistory] = useState<QuizHistory[]>([]);
  const [mastery, setMastery] = useState<MasteryRecord[]>([]);
  const [docConceptIds, setDocConceptIds] = useState<string[]>([]);
  const [rememberedSession, setRememberedSession] = useState(false);
  const [conceptNames, setConceptNames] = useState<Record<string, string>>({});
  const [recommendation, setRecommendation] = useState<QuizRecommendation | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [consent, setConsent] = useState(false);
  const [topic, setTopic] = useState("");
  const [query, setQuery] = useState("");
  const [topicOptions, setTopicOptions] = useState<string[]>([]);
  const [loadingTopics, setLoadingTopics] = useState(false);
  const [suggestingAI, setSuggestingAI] = useState(false);
  const [topicNote, setTopicNote] = useState("");
  // Count is the number of distinct, Quality-Gate-accepted MCQs, not the number
  // of LLM calls. /recommendations reports the usable pool without answer keys.
  const [availableCount, setAvailableCount] = useState<number | null>(null);
  const [batchProgress, setBatchProgress] = useState<{ attempt: number; limit: number; available: number; target: number } | null>(null);
  const [stopRequested, setStopRequested] = useState(false);
  const stopBatchRef = useRef(false);
  const workingRef = useRef(false);

  const loadStats = useCallback(async () => {
    if (!token) return;
    try {
      const [h, m] = await Promise.all([api.quizHistory(token), api.myMastery(token)]);
      const documentHistory = h.filter(row => row.document_id === documentId);
      setHistory(documentHistory);
      setMastery(m);
      // BKT storage is learner-wide. Derive document-related concept ids from
      // submitted Quiz answers for THIS document instead of showing global mastery.
      const recentSubmitted = documentHistory.filter(row => row.status === "submitted").slice(0, 12);
      const recentResults = await Promise.allSettled(recentSubmitted.map(row => api.getQuizResult(token, row.id)));
      const ids = new Set<string>();
      for (const row of recentResults) if (row.status === "fulfilled") {
        for (const answer of row.value.answers) ids.add(answer.concept_id);
      }
      setDocConceptIds([...ids]);
      // Restore a live server-side Quiz on refresh. Do not load its answer key.
      const unfinished = documentHistory.find(row => row.status === "in_progress");
      if (unfinished) {
        try {
          const restored = await api.getQuiz(token, unfinished.id);
          if (restored.status === "in_progress" && restored.document_id === documentId) {
            setSession(prev => prev ?? restored);
            setRememberedSession(true);
            if (user) {
              try {
                const raw = window.sessionStorage.getItem(`edumind:quiz:${user.id}:${documentId}:${restored.id}`);
                if (raw) {
                  const stored: unknown = JSON.parse(raw);
                  if (stored && typeof stored === "object" && !Array.isArray(stored)) {
                    const allowed = new Map(restored.questions.map(q => [q.item_id, new Set(q.options.map(o => o.option_id))]));
                    const safe: Record<string, string> = {};
                    for (const [key, value] of Object.entries(stored)) {
                      if (typeof value === "string" && allowed.get(key)?.has(value)) safe[key] = value;
                    }
                    setAnswers(previous => Object.keys(previous).length ? previous : safe);
                  }
                }
              } catch { /* Private storage may be unavailable; server Quiz still restores. */ }
            }
          }
        } catch { /* The session may have been submitted elsewhere or expired. */ }
      }
      // Mindmap accepted có thể cung cấp tên thật của khái niệm.
      // Nếu chưa có, giao diện đánh số thay vì lộ mã concept nội bộ.
      try { setConceptNames(conceptLabelsFromArtifacts(await api.listLearning(token, documentId))); }
      catch { setConceptNames({}); }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
    }
  }, [token, documentId, user, signOut]);
  useEffect(() => { void loadStats(); }, [loadStats]);
  const documentMastery = mastery.filter(row => docConceptIds.includes(row.concept_id));
  const focusConcepts = [...documentMastery].sort((a, b) => a.mastery - b.mastery).slice(0, 5);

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
    ]).then(([doc, chunks, artifacts]) => {
      if (cancelled) return;
      setTopicOptions(buildTopicSuggestions(doc.original_filename, chunks, artifacts));
    }).catch((e: unknown) => {
      if (cancelled) return;
      if (e instanceof ApiError && e.status === 401) signOut();
      else setTopicNote("Không tải được gợi ý chủ đề. Bạn vẫn có thể nhập thủ công.");
    }).finally(() => { if (!cancelled) setLoadingTopics(false); });
    return () => { cancelled = true; };
  }, [token, documentId, signOut]);

  useEffect(() => {
    if (!token || !hasChunks) {
      setAvailableCount(null);
      return;
    }
    let alive = true;
    setAvailableCount(null);
    void api.quizRecommendation(token, documentId, count)
      .then(value => { if (alive) setAvailableCount(value.selected_question_ids.length); })
      .catch(() => { if (alive) setAvailableCount(null); });
    return () => { alive = false; };
  }, [token, documentId, count, hasChunks]);

  async function readAvailableCount(): Promise<number> {
    if (!token) throw new Error("Bạn cần đăng nhập để lấy câu hỏi.");
    // This is a read-only recommendation: does not start Quiz or leak correct answers.
    const recommendation = await api.quizRecommendation(token, documentId, count);
    const available = recommendation.selected_question_ids.length;
    setAvailableCount(available);
    return available;
  }

  // Each generation call produces at most ONE MCQ. Rotate retrieval focus so
  // different source passages can be used while keeping the selected topic.
  function queryForAttempt(attempt: number): string {
    const t = topic.trim();
    const searches = [
      query.trim(),
      `${t}: các định nghĩa và khái niệm được mô tả trong tài liệu`,
      `${t}: đặc điểm, chức năng và vai trò được giải thích trong tài liệu`,
      `${t}: mối quan hệ, điều kiện và điểm khác nhau trong tài liệu`,
      `${t}: quy trình, trình tự hoặc các bước thực hiện trong tài liệu`,
      `${t}: các trường hợp, nguyên tắc và ứng dụng được nêu trong tài liệu`,
    ];
    return searches[attempt % searches.length].slice(0, 500);
  }

  function selectTopic(chosen: string) {
    setTopic(chosen);
    if (chosen.trim()) setQuery(topicQuestion("mcq", chosen));
    setTopicNote("");
    setError("");
  }

  async function suggestTopicsByAI() {
    if (!token || loading || suggestingAI || !hasChunks) return;
    if (!consent) {
      setError("Hãy đồng ý gửi đoạn trích PDF tới dịch vụ AI trước khi yêu cầu Gemini gợi ý.");
      return;
    }
    setSuggestingAI(true);
    setError("");
    setTopicNote("");
    try {
      const answer = await api.answerQuestion(token, documentId, aiTopicRequest());
      if (!answer.citations?.length) {
        setTopicNote("Gemini không có trích dẫn nguồn đủ rõ để đề xuất chủ đề. Bạn vẫn có thể chọn đề mục trong PDF.");
        return;
      }
      const suggestions = parseAiTopicSuggestions(answer.answer);
      if (!suggestions.length) {
        setTopicNote("AI không trả danh sách chủ đề phù hợp. Hãy chọn gợi ý có sẵn hoặc nhập thủ công.");
        return;
      }
      setTopicOptions(previous => mergeTopicSuggestions(suggestions, previous));
      setTopicNote(`Đã thêm gợi ý Gemini từ ${answer.citations.length} đoạn nguồn. Hãy chọn một chủ đề để tạo câu hỏi.`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(learningErrorMessage(e, "Không lấy được gợi ý chủ đề AI."));
    } finally {
      setSuggestingAI(false);
    }
  }

  async function action(operation: () => Promise<void>) {
    if (!token || workingRef.current) return;
    workingRef.current = true;
    setLoading(true);
    setError("");
    setMessage("");
    try { await operation(); }
    catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
      else setError(learningErrorMessage(e, "Có lỗi khi xử lý Quiz."));
    } finally {
      workingRef.current = false;
      setLoading(false);
    }
  }

  /** Fill the verified question pool up to the requested count, at most
   *  one real AI request at a time. Different attempts carry a diversity index
   *  and the backend supplies prior questions to the model. Stop on the bounded
   *  attempt budget, an API error, or user cancellation; never invent questions.
   */
  const generate = () => {
    if (!consent) {
      setError("Hãy xác nhận đồng ý xử lý AI trước khi tạo trắc nghiệm.");
      return;
    }
    if (topic.trim().length < 2 || query.trim().length < 2) {
      setError("Vui lòng chọn chủ đề và câu hỏi cụ thể trong PDF.");
      return;
    }
    stopBatchRef.current = false;
    setStopRequested(false);
    void action(async () => {
      if (!token) return;
      let available = await readAvailableCount();
      const target = count;
      const missing = Math.max(0, target - available);
      if (!missing) {
        setMessage(`Ngân hàng đã có đủ ${target} câu đạt kiểm định. Nhấn “Bắt đầu làm bài”.`);
        return;
      }
      // Explicitly bounded: the user opted in, but each AI call may incur cost.
      // Quality rejection or a repeated model answer must not stop the batch
      // prematurely. Four attempts per missing question gives the model room to
      // select another grounded claim while keeping paid calls explicitly bounded.
      const limit = Math.min(60, Math.max(8, missing * 4));
      let rejection = "";
      let failure = "";
      try {
        for (let attempt = 0; attempt < limit && available < target; attempt++) {
          if (stopBatchRef.current) break;
          setBatchProgress({ attempt: attempt + 1, limit, available, target });
          let artifact;
          try {
            artifact = await api.generateLearning(
              token, documentId, "mcq", queryForAttempt(attempt), topic.trim(), consent, attempt,
            );
          } catch (err) {
            // 409 (no validated evidence) is not resolved by repeating Gemini.
            failure = learningErrorMessage(err, "AI không tạo được câu hỏi.");
            break;
          }
          if (artifact.status !== "accepted") {
            rejection = reasonsForUser([
              ...artifact.rejection_reasons, ...artifact.warnings,
            ]).join(" ; ") || "Câu hỏi chưa vượt qua kiểm định nguồn PDF.";
          }
          let updated;
          try {
            updated = await readAvailableCount();
          } catch (err) {
            failure = learningErrorMessage(err, "Không kiểm tra được ngân hàng câu hỏi.");
            break;
          }
          available = updated;
          setBatchProgress({ attempt: attempt + 1, limit, available, target });
        }
      } finally {
        setBatchProgress(null);
        setStopRequested(false);
      }
      const finalMessage = available >= target
        ? `Đã có đủ ${available}/${target} câu hỏi đạt kiểm định. Nhấn “Bắt đầu làm bài” để luyện tập.`
        : `Hiện có ${available}/${target} câu hỏi đủ điều kiện. ${stopBatchRef.current
          ? "Đã dừng theo yêu cầu."
          : "Chưa thể bổ sung đủ câu từ PDF và Quality Gate hiện tại."}`;
      setMessage(finalMessage);
      if (failure) setError(failure);
      else if (rejection && available < target) setError(`Một số câu chưa đạt kiểm định: ${rejection}`);
    });
  };

  const start = (allowFewer = false) => {
    void action(async () => {
      if (!token) return;
      const available = await readAvailableCount();
      if (available === 0) {
        setError("Chưa có câu hỏi đủ điều kiện. Hãy tạo câu hỏi từ PDF trước.");
        return;
      }
      if (!allowFewer && available < count) {
        setError(`Bạn chọn ${count} câu nhưng ngân hàng chỉ có ${available} câu đạt kiểm định. Nhấn “Tạo đủ câu” hoặc chọn làm với ${available} câu hiện có.`);
        return;
      }
      const requested = allowFewer ? Math.min(count, available) : count;
      const next = await api.startQuiz(token, documentId, requested);
      setSession(next);
      setRememberedSession(false);
      setResult(null);
      setAnswers({});
      if (next.total_questions < requested) {
        setMessage(`Bộ luyện tập có ${next.total_questions}/${requested} câu đạt điều kiện chọn. Không tạo câu giả.`);
      }
    });
  };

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
    if (user) {
      try { window.sessionStorage.removeItem(`edumind:quiz:${user.id}:${documentId}:${session.id}`); } catch { /* optional device draft */ }
    }
    await loadStats();
  });

  return (
    <section className="panel space-y-4">
      <div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="graduation" size={24}/></span><div><p className="section-eyebrow">Thử sức với kiến thức</p><h2 className="section-title mt-1">Luyện tập trắc nghiệm</h2><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Làm bài, xem đáp án và khám phá những chủ đề cần ôn thêm.</p></div></div>
      <div className="space-y-4 rounded-2xl border border-violet-100 bg-violet-50/40 p-4 dark:border-violet-500/20 dark:bg-violet-500/5 sm:p-5">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="input-label" htmlFor="quiz-suggestions">Chủ đề gợi ý của bài</label>
            <button type="button" className="btn-secondary text-xs" disabled={loading || suggestingAI || loadingTopics || !hasChunks || !token || !consent} onClick={() => void suggestTopicsByAI()}>
              <UiIcon name="sparkles" size={16}/>{suggestingAI ? "Đang nhờ Gemini..." : "AI đề xuất thêm"}
            </button>
          </div>
          <select id="quiz-suggestions" className="input-field" value={topicOptions.includes(topic) ? topic : ""} disabled={loading || suggestingAI || !topicOptions.length} onChange={e => selectTopic(e.target.value)}>
            <option value="">{loadingTopics ? "Đang đọc PDF..." : topicOptions.length ? "Chọn một chủ đề từ tài liệu" : "Không có gợi ý — hãy nhập thủ công"}</option>
            {topicOptions.map(value => <option value={value} key={value}>{value}</option>)}
          </select>
          <p className="mt-2 text-xs leading-6 text-slate-600 dark:text-slate-300">Đề mục PDF được gợi ý tự động; chọn “AI đề xuất thêm” để Gemini gợi ý theo đoạn nguồn (có thể phát sinh chi phí).</p>
          {topicNote && <p role="status" className="mt-2 text-xs leading-6 text-violet-800 dark:text-violet-200">{topicNote}</p>}
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="input-label" htmlFor="quiz-topic">Chủ đề (có thể tự sửa)</label>
            <input id="quiz-topic" className="input-field" value={topic} disabled={loading} onChange={e => { const next = e.target.value; if (query === topicQuestion("mcq", topic)) setQuery(next.trim() ? topicQuestion("mcq", next) : ""); setTopic(next); }} minLength={2} maxLength={200} placeholder="Ví dụ: Các quan hệ trong Class Diagram" required />
          </div>
          <div>
            <label className="input-label" htmlFor="quiz-query">Bạn muốn hỏi về nội dung gì?</label>
            <input id="quiz-query" className="input-field" value={query} disabled={loading} onChange={e => setQuery(e.target.value)} minLength={2} maxLength={500} placeholder="Câu hỏi truy xuất kiến thức cụ thể từ PDF" required />
          </div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-700 dark:bg-slate-800/60 sm:p-5">
        <label className="text-sm font-semibold text-slate-700 dark:text-slate-200" htmlFor="quiz-count">Số câu muốn luyện tập</label>
        <input id="quiz-count" type="number" min={1} max={20} value={count} disabled={loading}
          onChange={e => setCount(Math.min(20, Math.max(1, Number(e.target.value)||1)))}
          className="w-20 rounded-xl border border-slate-200 bg-white p-3 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-white" />
        <button type="button" className="btn-secondary text-sm" disabled={loading || suggestingAI || !hasChunks || !topic.trim() || !query.trim() || !consent} onClick={generate}><UiIcon name="sparkles" size={17}/>{loading && batchProgress ? "Đang tạo câu..." : "Tạo đủ câu"}</button>
        <button type="button" className="btn-primary text-sm" disabled={loading || suggestingAI || !hasChunks} onClick={() => start()}><UiIcon name="play" size={17}/> Bắt đầu làm bài</button>
        <button type="button" className="btn-secondary text-sm" disabled={loading || suggestingAI || !hasChunks} onClick={() => void showRecommendation()}><UiIcon name="lightbulb" size={17}/> Gợi ý ôn tập</button>
        {loading && batchProgress && <button type="button" className="btn-secondary text-sm" disabled={stopRequested} onClick={() => { stopBatchRef.current = true; setStopRequested(true); }}>{stopRequested ? "Sẽ dừng sau yêu cầu này" : "Dừng tạo thêm"}</button>}
        {availableCount !== null && availableCount > 0 && availableCount < count && !loading &&
          <button type="button" className="btn-secondary text-sm" onClick={() => start(true)}>Làm với {availableCount} câu hiện có</button>}
      </div>
      <div className="space-y-1 text-xs leading-6 text-slate-600 dark:text-slate-300" role="status">
        <p>Ngân hàng câu hỏi hợp lệ: <strong>{availableCount === null ? "Đang kiểm tra" : `${availableCount}/${count} câu cần luyện`}</strong>. Chỉ câu hỏi được Quality Gate chấp nhận mới được tính.</p>
        <p>Mỗi lượt gọi AI hiện sinh tối đa 1 câu; tạo đủ số lượng có thể mất thời gian và phát sinh chi phí. Nếu PDF thiếu bằng chứng, hệ thống sẽ dừng, không tạo câu giả.</p>
        {batchProgress && <p className="font-semibold text-violet-700 dark:text-violet-300">Đang thực hiện lượt {batchProgress.attempt}/{batchProgress.limit} · Đã có {batchProgress.available}/{batchProgress.target} câu đạt kiểm định.</p>}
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
      {loading && !batchProgress && <p role="status" className="text-sm text-violet-700 dark:text-violet-300">Đang xử lý...</p>}
      {message && <p className="rounded-lg bg-violet-50 p-3 text-sm text-violet-900 dark:bg-violet-500/15 dark:text-violet-100">{message}</p>}
      {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{error}</p>}
      {rememberedSession && session?.status === "in_progress" && <p role="status" className="rounded-xl border border-sky-200 bg-sky-50 p-3 text-sm text-sky-800 dark:border-sky-900 dark:bg-sky-950/30 dark:text-sky-200">Đã khôi phục bài đang làm từ Backend. Lựa chọn tạm được giữ trong tab này (nếu trình duyệt cho phép).</p>}
      {session && <div className="space-y-5 border-t border-slate-100 pt-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-lg font-bold text-navy">Bài luyện tập</h3><span className="rounded-full bg-violet-50 px-3 py-1.5 text-xs font-bold text-violet-700">{session.total_questions} câu hỏi</span></div>
        <div aria-label="Tiến độ trả lời bài trắc nghiệm" className="space-y-1">
          <p className="text-xs text-slate-600 dark:text-slate-300">Đã chọn đáp án cho {session.questions.filter(q => !!answers[q.item_id]).length}/{session.total_questions} câu</p>
          <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700"><div className="h-full rounded-full bg-violet-600 transition-all" style={{ width: `${session.total_questions ? Math.round(100 * session.questions.filter(q => !!answers[q.item_id]).length / session.total_questions) : 0}%` }}/></div>
        </div>
        {session.questions.map(q => (
          <fieldset key={q.item_id} disabled={session.status === "submitted"} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
            <legend className="px-2 text-base font-bold leading-7 text-navy">Câu {q.position}: {q.question_text}</legend>
            {q.options.map(o => (
              <label key={o.option_id} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm leading-6 transition ${answers[q.item_id]===o.option_id ? "border-violet-400 bg-violet-50 text-violet-900 dark:border-violet-400 dark:bg-violet-500/20 dark:text-violet-100" : "border-slate-100 bg-slate-50/70 text-slate-700 hover:border-violet-200 hover:bg-white dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"}`}>
                <input type="radio" name={q.item_id} value={o.option_id} className="mt-1 accent-violet-700" checked={answers[q.item_id]===o.option_id}
                  onChange={() => setAnswers(prev=>{
                    const next = { ...prev, [q.item_id]: o.option_id };
                    if (user && session) {
                      try { window.sessionStorage.setItem(`edumind:quiz:${user.id}:${documentId}:${session.id}`, JSON.stringify(next)); } catch { /* no device storage permission */ }
                    }
                    return next;
                  })} />
                <span>{o.option_id}. {o.text}</span>
              </label>
            ))}
          </fieldset>
        ))}
        {session.status === "in_progress" && <button type="button" disabled={loading || suggestingAI} onClick={() => void submit()} className="btn-primary">Nộp bài và chấm điểm</button>}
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
      {focusConcepts.length > 0 && <section className="rounded-2xl border border-violet-200 bg-violet-50/60 p-5 dark:border-violet-500/30 dark:bg-violet-500/10">
        <h3 className="font-bold text-slate-900 dark:text-white">Hôm nay nên ôn gì?</h3>
        <p className="mt-1 text-xs leading-6 text-slate-600 dark:text-slate-300">Dựa trên BKT của các khái niệm xuất hiện trong tối đa 12 bài Quiz đã nộp gần nhất thuộc PDF này. Đây là thứ tự ưu tiên ôn, không phải lịch nhắc việc tự động.</p>
        <ul className="mt-3 space-y-2">{focusConcepts.map((item, index) => <li key={item.concept_id} className="flex items-center justify-between gap-2 rounded-xl bg-white p-3 text-sm dark:bg-slate-900"><span>{readableConceptLabel(item.concept_id, index, conceptNames)}</span><span className="font-semibold text-violet-700 dark:text-violet-300">{formatPercent(item.mastery)}</span></li>)}</ul>
        <button type="button" className="btn-secondary mt-3 text-xs" disabled={loading || !hasChunks} onClick={() => void showRecommendation()}>Lấy gợi ý Quiz thích ứng</button>
      </section>}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h3 className="font-bold text-navy">Lịch sử làm bài</h3>
          {history.length === 0 ? <p className="mt-2 text-sm text-slate-500 dark:text-slate-300">Chưa có phiên Quiz.</p> :
            history.slice(0, 16).map(h => <div key={h.id} className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 p-3 text-sm leading-7 text-slate-700 dark:bg-slate-800 dark:text-slate-200"><span>{formatDateTime(h.submitted_at || h.created_at)} · {quizStatusLabel(h.status)} · {h.correct_count === null ? `Tổng ${h.total_questions} câu` : `${h.correct_count}/${h.total_questions} câu đúng`}</span>{h.status === "submitted" && <button type="button" disabled={loading} className="text-xs font-semibold text-violet-700 hover:underline dark:text-violet-300" onClick={() => void action(async () => { if (token) { setResult(await api.getQuizResult(token, h.id)); setSession(null); } })}>Xem kết quả</button>}{h.status === "in_progress" && <button type="button" disabled={loading} className="text-xs font-semibold text-violet-700 hover:underline dark:text-violet-300" onClick={() => void action(async () => { if (token) { const loaded = await api.getQuiz(token, h.id); setSession(loaded); setResult(null); setAnswers({}); setRememberedSession(true); } })}>Tiếp tục bài</button>}</div>)}
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-700 dark:bg-slate-900">
          <h3 className="font-bold text-navy">Tiến độ ghi nhớ</h3>
          {documentMastery.length === 0 ? <p className="mt-2 text-sm text-slate-500 dark:text-slate-300">Chưa có kết quả BKT từ các bài Quiz đã nộp của tài liệu này.</p> :
            documentMastery.map((m, i) => <div key={m.concept_id} className="mt-3 rounded-xl bg-slate-50 p-3 dark:bg-slate-800"><div className="flex items-center justify-between gap-3 text-sm text-slate-800 dark:text-slate-100"><span className="min-w-0 font-medium">{readableConceptLabel(m.concept_id, i, conceptNames)}</span><span className="shrink-0 font-semibold text-violet-700 dark:text-violet-300">{formatPercent(m.mastery)}</span></div><p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{masteryLevelLabel(m.mastery_category)}</p><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700"><div className="h-full rounded-full bg-violet-600" style={{width: `${Math.round(Math.max(0, Math.min(1, m.mastery)) * 100)}%`}}/></div></div>)}
        </div>
      </div>
    </section>
  );
}
