"use client";
import { AnimatePresence } from "framer-motion";
import { QuestionFrame } from "@/components/question-frame";
import { useLibraryMotion, workspaceEase } from "@/components/library-motion";
import { SocraticHints } from "@/components/socratic-hints";
import { Celebration } from "@/components/celebration";

import { useCallback, useEffect, useRef, useState, useMemo } from "react";
import { useAuth } from "@/components/auth-provider";
import { api, ApiError } from "@/lib/api";
import { TopicPicker } from "@/components/topic-picker";
import { UiIcon } from "@/components/ui-icon";
import { LoadingSkeleton, MasteryBar } from "@/components/motion-primitives";
import { ContentReview } from "@/components/content-review";
import { EvidenceButton } from "@/components/evidence-button";
import { useStudy } from "@/components/study-provider";
import { cleanQuizOption, readableSentence } from "@/lib/text";
import { groupQuizQuestions, groupedSelection } from "@/lib/quiz-display";
import { isTypingTarget } from "@/lib/study-shortcuts";
import { useSearchParams } from "next/navigation";
import { conceptLabelsFromArtifacts } from "@/lib/mindmap-display";
import { buildTopicSuggestions, aiTopicRequest, mergeTopicSuggestions, parseAiTopicSuggestions, topicQuestion, learningErrorMessage } from "@/lib/topic-suggestions";
import { formatDateTime, formatPercent, masteryLevelLabel, quizStatusLabel, readableConceptLabel, reasonsForUser } from "@/lib/vi-labels";
import type { QuizHistory, QuizResult, QuizSession, MasteryRecord, QuizRecommendation } from "@/lib/types";

/** Bước 9: nguồn MCQ phải accepted từ Quality Gate; không sinh câu hỏi giả ở Frontend. */
export function DocumentQuiz({ documentId, hasChunks }: { documentId: string; hasChunks: boolean }) {
  const reducedMotion = useLibraryMotion();
  const [celebration, setCelebration] = useState<string | null>(null);
  const { token, user, signOut } = useAuth();
  const { focusMode, refreshMastery } = useStudy();
  const searchParams = useSearchParams();
  const focusConcept = searchParams.get("concept")?.slice(0, 128) || undefined;
  const focusTopic = searchParams.get("topic")?.slice(0, 200) || undefined;
  const [count, setCount] = useState(5);
  const [session, setSession] = useState<QuizSession | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const [activeQuestion, setActiveQuestion] = useState(0);
  const [showAll, setShowAll] = useState(false);
  const groups = useMemo(() => groupQuizQuestions(session?.questions ?? []), [session]);
  const displayQuestions = groups.map(group => group.question);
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
  const autoSourceRef = useRef<AbortController | null>(null);
  const workingRef = useRef(false);
  const autoStarted = useRef(false);
  const availableScope = useRef<string | null>(null);
  const recommendationScope = JSON.stringify([documentId, focusConcept, focusTopic, count]);
  const scope = JSON.stringify([user?.id, documentId, focusConcept, focusTopic]);
  const navigationScope = useRef(scope);
  navigationScope.current = scope;
  useEffect(() => () => { stopBatchRef.current = true; autoSourceRef.current?.abort(); }, []);
  useEffect(() => {
    autoStarted.current = false;
    setSession(null); setResult(null); setAnswers({}); setActiveQuestion(0); setRememberedSession(false);
  }, [documentId, focusConcept, focusTopic]);

  const loadStats = useCallback(async () => {
    if (!token) return;
    const expectedScope = navigationScope.current;
    try {
      const [h, m] = await Promise.all([api.quizHistory(token), api.myMastery(token)]);
      if (navigationScope.current !== expectedScope) return;
      const documentHistory = h.filter(row => row.document_id === documentId);
      setHistory(documentHistory);
      setMastery(m);
      // BKT storage is learner-wide. Derive document-related concept ids from
      // submitted Quiz answers for THIS document instead of showing global mastery.
      const recentSubmitted = documentHistory.filter(row => row.status === "submitted").slice(0, 12);
      const recentResults = await Promise.allSettled(recentSubmitted.map(row => api.getQuizResult(token, row.id)));
      if (navigationScope.current !== expectedScope) return;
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
          if (navigationScope.current === expectedScope && !focusConcept && !focusTopic && restored.status === "in_progress" && restored.document_id === documentId) {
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
      try { const artifacts = await api.listLearning(token, documentId); if (navigationScope.current === expectedScope) setConceptNames(conceptLabelsFromArtifacts(artifacts)); }
      catch { setConceptNames({}); }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) signOut();
    }
  }, [token, documentId, user, signOut, focusConcept, focusTopic]);
  useEffect(() => { void loadStats(); }, [loadStats]);
  const documentMastery = mastery.filter(row => docConceptIds.includes(row.concept_id));
  const focusConcepts = [...documentMastery].sort((a, b) => a.mastery - b.mastery).slice(0, 5);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    setTopicOptions([]);
    setTopic("");
    setQuery("");
    setTopicNote("");
    setLoadingTopics(true);
    void api.documentTopics(token, documentId, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      setTopicOptions(mergeTopicSuggestions(result.topics));
      if (focusTopic) { setTopic(focusTopic); setQuery(topicQuestion("mcq", focusTopic)); }
    }).catch((e: unknown) => {
      if (controller.signal.aborted) return;
      if (e instanceof ApiError && e.status === 401) signOut();
      else setTopicNote("Không tải được gợi ý chủ đề. Bạn vẫn có thể nhập thủ công.");
    }).finally(() => { if (!controller.signal.aborted) setLoadingTopics(false); });
    return () => controller.abort();
  }, [token, documentId, signOut, focusTopic]);

  useEffect(() => {
    if (!token || !hasChunks) {
      setAvailableCount(null);
      return;
    }
    let alive = true;
    const controller = new AbortController();
    availableScope.current = null;
    setAvailableCount(null);
    void api.quizRecommendation(token, documentId, count, { conceptId: focusConcept, topic: focusTopic }, controller.signal)
      .then(value => { if (alive) { availableScope.current = recommendationScope; setAvailableCount(value.selected_question_ids.length); } })
      .catch(() => { if (alive) setAvailableCount(null); });
    return () => { alive = false; controller.abort(); };
  }, [token, documentId, count, hasChunks, focusConcept, focusTopic]);

  async function readAvailableCount(): Promise<number> {
    if (!token) throw new Error("Bạn cần đăng nhập để lấy câu hỏi.");
    // This is a read-only recommendation: does not start Quiz or leak correct answers.
    const recommendation = await api.quizRecommendation(token, documentId, count, { conceptId: focusConcept, topic: focusTopic });
    const available = recommendation.selected_question_ids.length;
    setAvailableCount(available);
    return available;
  }

  // Each generation call produces at most ONE MCQ. Rotate retrieval focus so
  // different source passages can be used while keeping the selected topic.
  function queryForAttempt(attempt: number, selectedTopic = topic, selectedQuery = query): string {
    const t = selectedTopic.trim();
    const searches = [
      selectedQuery.trim(),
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
      setError("Hãy đồng ý gửi đoạn trích PDF tới dịch vụ AI trước khi yêu cầu OpenAI gợi ý.");
      return;
    }
    setSuggestingAI(true);
    setError("");
    setTopicNote("");
    try {
      const answer = await api.answerQuestion(token, documentId, aiTopicRequest());
      if (!answer.citations?.length) {
        setTopicNote("OpenAI không có trích dẫn nguồn đủ rõ để đề xuất chủ đề. Bạn vẫn có thể chọn đề mục trong PDF.");
        return;
      }
      const suggestions = parseAiTopicSuggestions(answer.answer);
      if (!suggestions.length) {
        setTopicNote("AI không trả danh sách chủ đề phù hợp. Hãy chọn gợi ý có sẵn hoặc nhập thủ công.");
        return;
      }
      setTopicOptions(previous => mergeTopicSuggestions(suggestions, previous));
      setTopicNote(`Đã thêm gợi ý OpenAI từ ${answer.citations.length} đoạn nguồn. Hãy chọn một chủ đề để tạo câu hỏi.`);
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
  const generate = (automatic = false) => {
    if (!consent) {
      setError("Hãy xác nhận đồng ý xử lý AI trước khi tạo trắc nghiệm.");
      return;
    }
    if (!automatic && (topic.trim().length < 2 || query.trim().length < 2)) {
      setError("Vui lòng chọn chủ đề và câu hỏi cụ thể trong PDF.");
      return;
    }
    const expectedScope = navigationScope.current;
    stopBatchRef.current = false;
    setStopRequested(false);
    void action(async () => {
      if (!token) return;
      let generationTopics = automatic ? mergeTopicSuggestions(focusTopic ? [focusTopic] : topicOptions) : [topic.trim()];
      if (automatic && !generationTopics.length) {
        const controller = new AbortController();
        autoSourceRef.current = controller;
        try {
          const [document, chunks] = await Promise.all([
            api.getDocument(token, documentId, controller.signal), api.getChunks(token, documentId, controller.signal),
          ]);
          generationTopics = buildTopicSuggestions(document.original_filename, chunks);
        } finally {
          controller.abort();
          if (autoSourceRef.current === controller) autoSourceRef.current = null;
        }
      }
      if (navigationScope.current !== expectedScope || stopBatchRef.current) return;
      if (!generationTopics.length) {
        setError("Chưa tìm được đề mục phù hợp trong PDF. Hãy dùng phần tự chọn chủ đề bên dưới hoặc kiểm tra nội dung nguồn.");
        return;
      }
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
          if (stopBatchRef.current || navigationScope.current !== expectedScope) break;
          const requestTopic = generationTopics[attempt % generationTopics.length];
          const requestQuery = queryForAttempt(attempt, requestTopic, automatic ? topicQuestion("mcq", requestTopic) : query);
          setBatchProgress({ attempt: attempt + 1, limit, available, target });
          let artifact;
          try {
            artifact = await api.generateLearning(
              token, documentId, "mcq", requestQuery, requestTopic, consent, attempt,
            );
          } catch (err) {
            // 409 (no validated evidence) is not resolved by repeating OpenAI.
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
          : failure ? "Tạo câu hỏi bị gián đoạn do lỗi dịch vụ; xem thông báo bên dưới."
          : "Chưa thể bổ sung đủ câu từ PDF và Quality Gate hiện tại."}`;
      setMessage(finalMessage);
      if (failure) setError(failure);
      else if (rejection && available < target) setError(`Một số câu chưa đạt kiểm định: ${rejection}`);
    });
  };

  const start = (allowFewer = false) => {
    const expectedScope = navigationScope.current;
    void action(async () => {
      if (!token) return;
      const available = await readAvailableCount();
      if (navigationScope.current !== expectedScope) return;
      if (available === 0) {
        setError("Chưa có câu hỏi đủ điều kiện. Hãy tạo câu hỏi từ PDF trước.");
        return;
      }
      if (!allowFewer && available < count) {
        setError(`Bạn chọn ${count} câu nhưng ngân hàng chỉ có ${available} câu đạt kiểm định. Nhấn “Tạo đủ câu” hoặc chọn làm với ${available} câu hiện có.`);
        return;
      }
      const requested = allowFewer ? Math.min(count, available) : count;
      const next = await api.startQuiz(token, documentId, requested, { conceptId: focusConcept, topic: focusTopic });
      if (navigationScope.current !== expectedScope) return;
      setSession(next);
      setActiveQuestion(0);
      setRememberedSession(false);
      setResult(null);
      setAnswers({});
      if (next.total_questions < requested) {
        setMessage(`Bộ luyện tập có ${next.total_questions}/${requested} câu đạt điều kiện chọn. Không tạo câu giả.`);
      }
    });
  };
  useEffect(() => {
    if (searchParams.get("start") !== "1" || autoStarted.current || availableScope.current !== recommendationScope || !hasChunks || !token || availableCount === null || loading || session) return;
    autoStarted.current = true;
    if (availableCount > 0) start(true);
    else setMessage("Chưa có câu hỏi đạt kiểm định cho chủ đề này. Bạn có thể tạo câu hỏi sau khi xác nhận xử lý AI.");
  }, [searchParams, hasChunks, token, availableCount, loading, session, recommendationScope]);

  const showRecommendation = () => action(async () => {
    if (!token) return;
    setRecommendation(await api.quizRecommendation(token, documentId, count, { conceptId: focusConcept, topic: focusTopic }));
  });

  const submit = () => action(async () => {
    if (!token || !session) return;
    const expectedScope = navigationScope.current;
    const payload = session.questions.map(q => ({ item_id: q.item_id, selected_option_id: answers[q.item_id] }));
    if (payload.some(a => !a.selected_option_id)) {
      setActiveQuestion(groups.findIndex(group => group.members.some(q => !answers[q.item_id])));
      setError("Hãy chọn một đáp án cho mỗi câu trước khi nộp bài.");return;
    }
    const graded = await api.submitQuiz(token, session.id, payload);
    if (navigationScope.current !== expectedScope) return;
    setResult(graded);
    if (graded.score_percent >= 80) setCelebration(session.id);
    setSession({ ...session, status: "submitted" });
    if (user) {
      try { window.sessionStorage.removeItem(`edumind:quiz:${user.id}:${documentId}:${session.id}`); } catch { /* optional device draft */ }
    }
    await loadStats();
    await refreshMastery();
  });

  function selectAnswer(itemId: string, optionId: string) {
    setAnswers(previous => {
      const next = { ...previous, ...groupedSelection(groups, itemId, optionId) };
      if (user && session) {
        try { window.sessionStorage.setItem(`edumind:quiz:${user.id}:${documentId}:${session.id}`, JSON.stringify(next)); } catch { /* optional device draft */ }
      }
      return next;
    });
  }
  useEffect(() => {
    if (!focusMode || !session || session.status !== "in_progress") return;
    const keydown = (event: KeyboardEvent) => {
      const radioNumberKey = /^[1-4]$/.test(event.key) && event.target instanceof HTMLInputElement && event.target.type === "radio" && !event.target.closest("dialog");
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || isTypingTarget(event.target) && !radioNumberKey) return;
      const question = displayQuestions[activeQuestion];
      if (/^[1-4]$/.test(event.key)) {
        const option = question?.options[Number(event.key) - 1];
        if (option) { event.preventDefault(); selectAnswer(question.item_id, option.option_id); }
      } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault(); setActiveQuestion(index => Math.max(0, Math.min(displayQuestions.length - 1, index + (event.key === "ArrowLeft" ? -1 : 1))));
      }
    };
    window.addEventListener("keydown", keydown); return () => window.removeEventListener("keydown", keydown);
  });

  return (
    <section className="panel edm-compact-quiz space-y-4">
      <Celebration eventId={celebration}/>
      {(focusConcept || focusTopic) && <p className="soft-note">Luyện riêng chủ đề: {focusTopic || "Khái niệm đã chọn"}. Ngân hàng và phiên mới chỉ chọn câu khớp bộ lọc. <a className="font-semibold underline" href={`/documents/${encodeURIComponent(documentId)}/quiz`}>Bỏ lọc</a></p>}
      <div className="flex items-start gap-3"><span className="icon-tile"><UiIcon name="graduation" size={24}/></span><div><p className="section-eyebrow">Thử sức với kiến thức</p><h2 className="section-title mt-1">Luyện tập trắc nghiệm</h2><p className="mt-1 text-sm text-muted dark:text-slate-300">Làm bài, xem đáp án và khám phá những chủ đề cần ôn thêm.</p></div></div>
      <div className="space-y-3 rounded-xl border border-primary/20 bg-primary-soft/40 p-4" data-quiz-mode="automatic">
        <div><h3 className="font-semibold">Tạo trắc nghiệm tự động</h3><p className="mt-1 text-sm leading-6 text-muted">Chọn số câu, AI tự lấy đề mục từ PDF để tạo câu hỏi. Không cần chọn hay nhập chủ đề; chỉ câu đạt kiểm định mới được đưa vào bài.</p></div>
        <label className="flex items-center gap-2 text-xs leading-6 text-fg dark:text-slate-200">
          <input type="checkbox" disabled={loading} checked={consent} onChange={e => setConsent(e.target.checked)} />
          Tôi có quyền sử dụng PDF và đồng ý gửi đoạn trích tới AI bên ngoài. Tối đa 60 lượt mỗi lần tạo, có thể phát sinh chi phí; tôi có thể dừng tạo thêm.
        </label>
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface-2/70 p-4 dark:border-slate-700 dark:bg-slate-800/60 sm:p-4">
          <label className="text-sm font-semibold text-fg dark:text-slate-200" htmlFor="quiz-count">Số câu muốn luyện tập</label>
          <input id="quiz-count" type="number" min={1} max={20} value={count} disabled={loading}
            onChange={e => setCount(Math.min(20, Math.max(1, Number(e.target.value)||1)))}
            className="w-20 rounded-xl border border-line bg-surface p-3 text-sm text-fg dark:border-slate-600 dark:bg-slate-900 dark:text-white" />
          <button type="button" className="btn-secondary text-sm" disabled={loading || suggestingAI || !hasChunks || !consent} onClick={() => generate(true)}><UiIcon name="sparkles" size={17}/>{loading && batchProgress ? "Đang tạo câu..." : "Tạo trắc nghiệm tự động"}</button>
          <button type="button" className="btn-primary text-sm" disabled={loading || suggestingAI || !hasChunks} onClick={() => start()}><UiIcon name="play" size={17}/> Bắt đầu làm bài</button>
          <button type="button" className="btn-secondary text-sm" disabled={loading || suggestingAI || !hasChunks} onClick={() => void showRecommendation()}><UiIcon name="lightbulb" size={17}/> Gợi ý ôn tập</button>
          {loading && batchProgress && <button type="button" className="btn-secondary text-sm" disabled={stopRequested} onClick={() => { stopBatchRef.current = true; setStopRequested(true); }}>{stopRequested ? "Sẽ dừng sau yêu cầu này" : "Dừng tạo thêm"}</button>}
          {availableCount !== null && availableCount > 0 && availableCount < count && !loading &&
            <button type="button" className="btn-secondary text-sm" onClick={() => start(true)}>Làm với {availableCount} câu hiện có</button>}
        </div>
        <div className="space-y-1 text-xs leading-6 text-muted dark:text-slate-300" role="status">
          <p>Ngân hàng câu hỏi hợp lệ: <strong>{availableCount === null ? "Đang kiểm tra" : `${availableCount}/${count} câu cần luyện`}</strong>. Chỉ câu hỏi được Quality Gate chấp nhận mới được tính.</p>
          <p>Mỗi lượt gọi AI hiện sinh tối đa 1 câu; tạo đủ số lượng có thể mất thời gian và phát sinh chi phí. Nếu PDF thiếu bằng chứng, hệ thống sẽ dừng, không tạo câu giả.</p>
          {batchProgress && <p className="font-semibold text-primary dark:text-violet-300">Đang thực hiện lượt {batchProgress.attempt}/{batchProgress.limit} · Đã có {batchProgress.available}/{batchProgress.target} câu đạt kiểm định.</p>}
        </div>
      </div>
      <details className="rounded-xl border border-line p-3" data-quiz-mode="topic" open={Boolean(focusTopic)}>
        <summary className="cursor-pointer text-sm font-semibold text-primary">Tự chọn chủ đề (tùy chọn)</summary>
        <p className="mt-2 text-xs leading-6 text-muted">Dùng số câu và xác nhận xử lý AI ở phía trên. Chọn chủ đề khi muốn tập trung tạo thêm câu hỏi về một nội dung cụ thể.</p>
        <div className="space-y-4 rounded-xl border border-primary/20 bg-primary-soft/40 p-4 dark:border-violet-500/20 dark:bg-violet-500/5 sm:p-4">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="input-label" htmlFor="quiz-suggestions">Chủ đề gợi ý của bài</label>
              <button type="button" className="btn-secondary text-xs" disabled={loading || suggestingAI || loadingTopics || !hasChunks || !token || !consent} onClick={() => void suggestTopicsByAI()}>
                <UiIcon name="sparkles" size={16}/>{suggestingAI ? "Đang nhờ OpenAI..." : "AI đề xuất thêm"}
              </button>
            </div>
            <TopicPicker id="quiz-suggestions" value={topic} options={topicOptions}
              placeholder={loadingTopics ? "Đang đọc PDF..." : topicOptions.length ? "Chọn một chủ đề từ tài liệu" : "Không có gợi ý — hãy nhập thủ công"}
              disabled={loading || suggestingAI || !topicOptions.length} onChange={selectTopic}/>
            <p className="mt-2 text-xs leading-6 text-muted dark:text-slate-300">Đề mục PDF được gợi ý tự động; chọn “AI đề xuất thêm” để OpenAI gợi ý theo đoạn nguồn (có thể phát sinh chi phí).</p>
            {topicNote && <p role="status" className="mt-2 text-xs leading-6 text-primary dark:text-violet-200">{topicNote}</p>}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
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
        <button type="button" className="btn-secondary mt-3" disabled={loading || suggestingAI || !hasChunks || !topic.trim() || !query.trim() || !consent} onClick={() => generate(false)}><UiIcon name="sparkles" size={17}/> Tạo câu hỏi theo chủ đề</button>
      </details>
      {recommendation && <div className="rounded-xl border border-primary/30 bg-primary-soft/70 p-3.5 text-sm leading-7 text-fg dark:border-violet-500/30 dark:bg-violet-500/10 dark:text-slate-100">
        <strong className="text-primary dark:text-violet-200">Gợi ý câu hỏi tiếp theo:</strong> {recommendation.selected_question_ids.length} câu đủ điều kiện
        <p className="mt-1">Mục tiêu: yếu {recommendation.requested_counts.weak}, trung bình {recommendation.requested_counts.medium}, khá {recommendation.requested_counts.strong}.</p>
        <p>Thực tế: yếu {recommendation.actual_counts.weak}, trung bình {recommendation.actual_counts.medium}, khá {recommendation.actual_counts.strong}.</p>
        {recommendation.fallback_reasons.length>0 && <p className="mt-2 text-amber-900 dark:text-amber-200">Lưu ý: {reasonsForUser(recommendation.fallback_reasons).join("; ")}</p>}
      </div>}
      {loading && !batchProgress && <LoadingSkeleton label="Đang xử lý bài trắc nghiệm..."/>}
      {message && <p className="rounded-lg bg-primary-soft p-3 text-sm text-primary dark:bg-violet-500/15 dark:text-violet-100">{message}</p>}
      {error && <div role="alert" className="rounded-lg bg-danger-soft p-3 text-sm text-danger dark:bg-rose-950/40 dark:text-rose-200"><p>{error}</p>{session?.status === "in_progress" && <button type="button" className="btn-secondary mt-3" disabled={loading} onClick={() => void submit()}>Thử nộp lại bài</button>}</div>}
      {rememberedSession && session?.status === "in_progress" && <p role="status" className="rounded-xl border border-info/30 bg-info-soft p-3 text-sm text-info dark:border-sky-900 dark:bg-sky-950/30 dark:text-sky-200">Đã khôi phục bài đang làm từ Backend. Lựa chọn tạm được giữ trong tab này (nếu trình duyệt cho phép).</p>}
      {session && <div className="space-y-4 border-t border-line pt-4">
        <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="text-lg font-bold text-fg">Bài luyện tập</h3><span className="rounded-full bg-primary-soft px-3 py-1.5 text-xs font-bold text-primary">{session.total_questions} câu hỏi</span></div>
        <div aria-label="Tiến độ trả lời bài trắc nghiệm" className="space-y-1">
          <p className="text-xs text-muted dark:text-slate-300">Đã chọn đáp án cho {session.questions.filter(q => !!answers[q.item_id]).length}/{session.total_questions} câu</p>
          <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700"><div className="edm-progress-fill h-full rounded-full bg-violet-600" style={{ transform: `scaleX(${session.total_questions ? session.questions.filter(q => !!answers[q.item_id]).length / session.total_questions : 0})` }}/></div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3" aria-label="Chuyển câu hỏi">
          <button type="button" className="btn-secondary" disabled={activeQuestion <= 0} onClick={() => setActiveQuestion(i => i - 1)}>Câu trước</button>
          <span className="text-sm tabular-nums text-muted" aria-live="polite">Câu {activeQuestion + 1}/{displayQuestions.length}</span>
          <button type="button" className="btn-secondary" disabled={activeQuestion >= displayQuestions.length - 1} onClick={() => setActiveQuestion(i => i + 1)}>Câu tiếp theo</button>
        </div>
        <button type="button" className="btn-secondary text-xs" aria-pressed={showAll} onClick={() => setShowAll(value => !value)}>{showAll ? "Làm từng câu" : "Xem toàn bộ câu hỏi"}</button>
        {displayQuestions.length < session.questions.length && <p className="text-xs text-muted">Đã gộp {session.questions.length - displayQuestions.length} câu trùng nội dung. Lựa chọn được đồng bộ với các mục gốc khi nộp bài.</p>}
        <AnimatePresence initial={false} mode="popLayout">{displayQuestions.map((q, questionIndex) => (!showAll && questionIndex !== activeQuestion ? null : (
          <QuestionFrame initial={reducedMotion ? false : { opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: reducedMotion ? 0 : -10 }} transition={{ duration: reducedMotion ? 0 : .18, ease: workspaceEase }} key={q.item_id} hidden={!showAll && questionIndex !== activeQuestion} disabled={session.status === "submitted"} className="space-y-4 rounded-xl border border-line bg-surface p-3.5 dark:border-slate-700 dark:bg-slate-900">
            <legend className="px-2 text-base font-bold leading-7 text-fg">Câu {questionIndex + 1}: {readableSentence(q.question_text)}</legend>
            {session.status === "in_progress" && <SocraticHints key={q.item_id} question={readableSentence(q.question_text)}/>}
            {q.options.map((o, optionIndex) => (
              <label key={o.option_id} data-feedback={result?.answers.find(a => a.item_id === q.item_id)?.correct_option_id === o.option_id ? "correct" : result && answers[q.item_id] === o.option_id ? "wrong" : undefined} className={`edm-quiz-option flex cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm leading-6 transition ${answers[q.item_id]===o.option_id ? "border-violet-400 bg-primary-soft text-primary dark:border-violet-400 dark:bg-violet-500/20 dark:text-violet-100" : "border-line bg-surface-2/70 text-fg hover:border-violet-200 hover:bg-white dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"}`}>
                <input type="radio" name={q.item_id} value={o.option_id} className="sr-only" checked={answers[q.item_id]===o.option_id}
                  onChange={() => selectAnswer(q.item_id, o.option_id)} />
                <span className="edm-option-keycap" aria-hidden="true">{String.fromCharCode(65 + optionIndex)}</span><span>{cleanQuizOption(o.text)}</span>
                {result?.answers.find(a => a.item_id === q.item_id)?.correct_option_id === o.option_id && <span className="ml-auto font-semibold">Đáp án đúng</span>}
              </label>
            ))}
            {!result && (showAll || questionIndex===activeQuestion) && <ContentReview documentId={documentId} target={{type:"quiz_item",id:q.item_id}}/>}
          </QuestionFrame>
        )))}</AnimatePresence>
        {session.status === "in_progress" && <button type="button" disabled={loading || suggestingAI} onClick={() => void submit()} className="btn-primary">Nộp bài và chấm điểm</button>}
      </div>}
      {result && <section aria-label="Kết quả" className={`edm-enter ${result.score_percent >= 80 ? "edm-quiz-success" : ""} space-y-4 rounded-2xl border border-primary/30 bg-gradient-to-br from-primary-soft to-surface p-3.5 dark:border-violet-500/30 sm:p-4`}>
        <p className="section-eyebrow">Kết quả của bạn</p><div className="flex flex-wrap items-center gap-3"><strong className="text-4xl font-bold text-primary dark:text-violet-300">{result.score_percent}%</strong><div><h3 className="font-bold text-fg">Bạn làm đúng {result.correct_count}/{result.total_questions} câu</h3><p className="mt-1 text-sm text-muted dark:text-slate-300">Xem đáp án và lời giải chi tiết bên dưới.</p></div></div>
        {result.answers.map(a => <div key={a.item_id} className={`rounded-xl border p-4 text-sm text-fg ${a.is_correct ? "edm-answer-correct" : "edm-answer-wrong"}`}>
          <p className="flex items-center gap-2"><UiIcon name={a.is_correct ? "check" : "x"} size={18} className={a.is_correct ? "text-success" : "text-danger"}/><strong>{a.is_correct ? "Đúng" : "Sai"}.</strong> <span>{session ? `Đã chọn: ${cleanQuizOption(session.questions.find(q => q.item_id === a.item_id)?.options.find(o => o.option_id === a.selected_option_id)?.text ?? a.selected_option_id)}; đáp án đúng: ${cleanQuizOption(session.questions.find(q => q.item_id === a.item_id)?.options.find(o => o.option_id === a.correct_option_id)?.text ?? a.correct_option_id)}` : "Kết quả đã được chấm trên máy chủ"}</span></p>
          {!a.is_correct && <h4 className="mt-3 font-bold text-danger">Phân tích lỗi sai</h4>}
          {!a.is_correct && <p className="mt-1 text-xs text-muted">So sánh lựa chọn của bạn với đáp án đúng và lời giải dưới đây. Mở dẫn chứng để kiểm tra định nghĩa, điều kiện hoặc công thức bạn đã bỏ sót.</p>}
          <p className="mt-2 leading-7">{a.explanation}</p>
          <ContentReview documentId={documentId} target={{type:"quiz_item",id:a.item_id}}/>
          <p className="mt-2 text-xs text-muted dark:text-slate-300">{readableConceptLabel(a.concept_id, result.answers.findIndex(x => x.item_id === a.item_id), conceptNames)} · Mức nắm vững ước lượng: {formatPercent(a.mastery_next)}</p>
          <MasteryBar value={a.mastery_next} label={`Mức nắm vững sau câu ${result.answers.indexOf(a) + 1}`}/>
          {a.evidence_ids.length > 0 && <div className="mt-3"><EvidenceButton label="Xem trong nội dung gốc" target={{ documentId, artifactId: a.source_artifact_id ?? undefined, evidenceIds: a.evidence_ids }}/></div>}
        </div>)}
      </section>}
      {focusConcepts.length > 0 && <section className="rounded-xl border border-primary/30 bg-primary-soft/60 p-3.5 dark:border-violet-500/30 dark:bg-violet-500/10">
        <h3 className="font-bold text-fg dark:text-white">Hôm nay nên ôn gì?</h3>
        <p className="mt-1 text-xs leading-6 text-muted dark:text-slate-300">Dựa trên BKT của các khái niệm xuất hiện trong tối đa 12 bài Quiz đã nộp gần nhất thuộc PDF này. Đây là thứ tự ưu tiên ôn, không phải lịch nhắc việc tự động.</p>
        <ul className="mt-3 space-y-2">{focusConcepts.map((item, index) => <li key={item.concept_id} className="flex items-center justify-between gap-2 rounded-xl bg-surface p-3 text-sm dark:bg-slate-900"><span>{readableConceptLabel(item.concept_id, index, conceptNames)}</span><span className="font-semibold text-primary dark:text-violet-300">{formatPercent(item.mastery)}</span></li>)}</ul>
        <button type="button" className="btn-secondary mt-3 text-xs" disabled={loading || !hasChunks} onClick={() => void showRecommendation()}>Lấy gợi ý Quiz thích ứng</button>
      </section>}
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-line bg-surface p-3.5 dark:border-slate-700 dark:bg-slate-900">
          <h3 className="font-bold text-fg">Lịch sử làm bài</h3>
          {history.length === 0 ? <p className="mt-2 text-sm text-muted dark:text-slate-300">Chưa có phiên Quiz.</p> :
            history.slice(0, 16).map(h => <div key={h.id} className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-surface-2 p-3 text-sm leading-7 text-fg dark:bg-slate-800 dark:text-slate-200"><span>{formatDateTime(h.submitted_at || h.created_at)} · {quizStatusLabel(h.status)} · {h.correct_count === null ? `Tổng ${h.total_questions} câu` : `${h.correct_count}/${h.total_questions} câu đúng`}</span>{h.status === "submitted" && <button type="button" disabled={loading} className="text-xs font-semibold text-primary hover:underline dark:text-violet-300" onClick={() => void action(async () => { if (token) { setResult(await api.getQuizResult(token, h.id)); setSession(null); } })}>Xem kết quả</button>}{h.status === "in_progress" && <button type="button" disabled={loading} className="text-xs font-semibold text-primary hover:underline dark:text-violet-300" onClick={() => void action(async () => { if (token) { const loaded = await api.getQuiz(token, h.id); setSession(loaded); setActiveQuestion(0); setResult(null); setAnswers({}); setRememberedSession(true); } })}>Tiếp tục bài</button>}</div>)}
        </div>
        <div className="rounded-xl border border-line bg-surface p-3.5 dark:border-slate-700 dark:bg-slate-900">
          <h3 className="font-bold text-fg">Tiến độ ghi nhớ</h3>
          {documentMastery.length === 0 ? <p className="mt-2 text-sm text-muted dark:text-slate-300">Chưa có kết quả BKT từ các bài Quiz đã nộp của tài liệu này.</p> :
            documentMastery.map((m, i) => <div key={m.concept_id} className="mt-3 rounded-xl bg-surface-2 p-3 dark:bg-slate-800"><div className="flex items-center justify-between gap-3 text-sm text-fg dark:text-slate-100"><span className="min-w-0 font-medium">{readableConceptLabel(m.concept_id, i, conceptNames)}</span><span className="shrink-0 font-semibold text-primary dark:text-violet-300">{formatPercent(m.mastery)}</span></div><p className="mt-1 text-xs text-muted dark:text-slate-400">{masteryLevelLabel(m.mastery_category)}</p><MasteryBar value={m.mastery} label={`Mức nắm vững ${readableConceptLabel(m.concept_id, i, conceptNames)}`}/></div>)}
        </div>
      </div>
    </section>
  );
}
