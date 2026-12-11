"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AuthGuard } from "@/components/auth-guard";
import { useAuth } from "@/components/auth-provider";
import { CountUp, MasteryBar } from "@/components/motion-primitives";
import { PriorityReview } from "@/components/priority-review";
import { ActivityBento } from "@/components/activity-bento";
import { useStudy } from "@/components/study-provider";
import { UiIcon } from "@/components/ui-icon";
import { conceptLabelsFromArtifacts } from "@/lib/mindmap-display";
import { readableConceptLabel } from "@/lib/vi-labels";
import { ApiError, api } from "@/lib/api";
import { listReadingProgress, listRecentQuestions, type ReadingProgress, type RecentQuestion } from "@/lib/learning-local";
import type { DashboardQuizPoint, DocumentItem, FlashcardPayload, LearningArtifact, StudentDashboard } from "@/lib/types";

const dateLabel = (v: string) => new Date(v).toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
const pct = (v: number | null) => v === null ? "—" : `${v.toFixed(1)}%`;
function EmptyState({ title, note }: { title: string; note: string }) { return <div className="flex min-h-[120px] flex-col items-center justify-center rounded-xl border border-dashed border-line bg-surface-2/70 px-4 py-6 text-center dark:border-slate-700 dark:bg-slate-800/40"><UiIcon name="book" size={30} className="mb-3 text-violet-400"/><p className="text-sm font-semibold text-fg dark:text-slate-200">{title}</p><p className="mt-1 text-xs leading-6 text-muted dark:text-slate-400">{note}</p></div>; }

function TrendChart({ scores }: { scores: DashboardQuizPoint[] }) {
  // Only show real submitted quizzes in the last seven days; do not synthesize sample chart data.
  const start = Date.now() - 7 * 24 * 60 * 60 * 1000;
  const week = scores.filter(item => new Date(item.submitted_at).getTime() >= start).slice(-12);
  if (!week.length) return <EmptyState title="Chưa có điểm trong tuần" note="Sau khi hoàn thành Quiz, tiến độ sẽ được hiển thị tại đây." />;
  const points = week.map((p,i) => ({x: week.length===1?380:60+640*i/(week.length-1),y:208-175*Math.max(0,Math.min(100,p.score_percent))/100}));
  const curve = points.reduce((path,p,i) => {
    if(i===0) return `M ${p.x} ${p.y}`;
    const a=points[i-1], middle=(a.x+p.x)/2;
    return `${path} C ${middle} ${a.y}, ${middle} ${p.y}, ${p.x} ${p.y}`;
  },"");
  const fill = `${curve} L ${points[points.length-1].x} 208 L ${points[0].x} 208 Z`;
  return <div className="mt-3"><svg className="w-full" viewBox="0 0 760 248" role="img" aria-label={`Biểu đồ điểm của ${week.length} bài trắc nghiệm trong 7 ngày qua`}>
    <defs><linearGradient id="edumind-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="rgb(var(--chart))" stopOpacity=".32"/><stop offset="100%" stopColor="rgb(var(--chart))" stopOpacity=".01"/></linearGradient></defs>
    {[0,25,50,75,100].map(level=><g key={level}><line x1="60" x2="700" y1={208-1.75*level} y2={208-1.75*level} stroke="currentColor" className="text-slate-200 dark:text-slate-700" strokeDasharray="3 7"/><text x="50" y={212-1.75*level} fontSize="12" fill="rgb(var(--text-muted))" textAnchor="end">{level}</text></g>)}
    <path d={fill} fill="url(#edumind-area)"/><path className="edm-chart-line" pathLength={1} d={curve} fill="none" stroke="rgb(var(--chart))" strokeWidth="3.5" strokeLinecap="round"/>
    {points.map((p,i)=><circle key={week[i].session_id} cx={p.x} cy={p.y} r="5" fill="rgb(var(--chart))" stroke="rgb(var(--surface))" strokeWidth="2"><title>{dateLabel(week[i].submitted_at)}: {pct(week[i].score_percent)}</title></circle>)}
    <text x="60" y="239" fill="rgb(var(--text-muted))" fontSize="12">{dateLabel(week[0].submitted_at)}</text><text x="700" y="239" fill="rgb(var(--text-muted))" fontSize="12" textAnchor="end">{dateLabel(week[week.length-1].submitted_at)}</text>
  </svg><p className="mt-1 flex items-center gap-2 text-xs text-muted dark:text-slate-400"><span aria-hidden className="h-0.5 w-5 bg-primary"/>Đường biểu diễn điểm Quiz · {week.length} bài đã nộp trong 7 ngày</p></div>;
}

type RecommendedCard = { artifact: LearningArtifact; data: FlashcardPayload; name: string };
function DashboardContent() {
  const { preferences } = useStudy();
  const { token, user, signOut } = useAuth();
  const [report, setReport] = useState<StudentDashboard|null>(null);
  const [documents,setDocuments] = useState<DocumentItem[]>([]);
  const [progress,setProgress] = useState<ReadingProgress[]>([]);
  const [questions,setQuestions] = useState<RecentQuestion[]>([]);
  const [flashcard,setFlashcard] = useState<RecommendedCard|null>(null);
  const [conceptNames,setConceptNames] = useState<Record<string, string>>({});
  const [flipped,setFlipped] = useState(false);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const refresh = useCallback(async (signal?: AbortSignal) => {
    if (!token) return;
    setError("");
    try {
      const [overview, docList] = await Promise.all([api.studentDashboard(token,signal),api.listDocuments(token,signal)]);
      if(signal?.aborted) return;
      setReport(overview); setDocuments(docList);
      if(user){setProgress(listReadingProgress(user.id));setQuestions(listRecentQuestions(user.id));}
      const completed = docList.filter(d=>["completed","processed","ready"].includes(d.status)).slice(0,preferences.lowBandwidth ? 3 : 8);
      const artifacts=await Promise.allSettled(completed.map(d=>api.listLearning(token,d.id,signal)));
      if(signal?.aborted) return;
      const options: RecommendedCard[]=[];
      artifacts.forEach((result,i)=>{
        if(result.status!=="fulfilled") return;
        result.value.filter(a=>a.status==="accepted"&&a.payload?.kind==="flashcard").forEach(a=>{
          if(a.payload?.kind==="flashcard") options.push({artifact:a,data:a.payload,name:completed[i].original_filename});
        });
      });
      const sourcedNames: Record<string, string> = {};
      artifacts.forEach(result => { if(result.status === "fulfilled") Object.assign(sourcedNames, conceptLabelsFromArtifacts(result.value)); });
      setConceptNames(sourcedNames);
      options.sort((a,b)=>b.artifact.created_at.localeCompare(a.artifact.created_at));
      setFlashcard(options[0]??null); setFlipped(false);
    } catch(err) {
      if(err instanceof Error&&err.name==="AbortError") return;
      if(err instanceof ApiError&&err.status===401){signOut();return;}
      if(!signal?.aborted)setError(err instanceof Error?err.message:"Không tải được thống kê học tập.");
    } finally {if(!signal?.aborted)setLoading(false);}
  },[token,user,signOut,preferences.lowBandwidth]);
  useEffect(()=>{const ctrl=new AbortController();void refresh(ctrl.signal);return ()=>ctrl.abort();},[refresh]);
  const activeReads = useMemo(()=>progress.filter(p=>p.page>0&&p.page<p.totalPages&&documents.some(d=>d.id===p.documentId)).slice(0,3),[progress,documents]);
  const docName=(id:string)=>documents.find(d=>d.id===id)?.original_filename??"Tài liệu";
  const s=report?.summary, m=report?.mastery_distribution;
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3"><div><p className="section-eyebrow">Không gian của bạn</p><h1 className="mt-2 text-xl font-bold tracking-tight text-fg dark:text-slate-50 sm:text-2xl">Chào {user?.full_name?.split(" ").slice(-1)[0]||"bạn"}<span className="text-violet-600">,</span> tiếp tục học nhé!</h1><p className="mt-2 text-sm text-muted dark:text-slate-400">Theo dõi hành trình, mở tài liệu và ôn tập theo nhịp riêng của bạn.</p></div><button type="button" disabled={loading} onClick={()=>{setLoading(true);void refresh();}} className="btn-secondary text-sm"><UiIcon name="refresh" size={16}/>{loading?"Đang tải...":"Làm mới"}</button></div>
    {error&&<p className="rounded-xl bg-danger-soft px-4 py-3 text-sm text-danger" role="alert">{error}</p>}
    {loading&&!report?<div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" role="status" aria-label="Đang tải thống kê học tập"><span className="sr-only">Đang tổng hợp dữ liệu học tập...</span>{Array.from({length:4},(_,i)=><div key={i} className="edm-skeleton rounded-2xl border border-line bg-surface p-3.5 sm:p-4"><div className="mb-3 h-4 w-1/2 rounded-full bg-surface-3"/><div className="h-8 w-1/3 rounded-full bg-surface-3"/></div>)}</div>:!s||!report||!m?<EmptyState title="Chưa thể tải Dashboard" note="Hãy kiểm tra Backend và thử lại."/>:<>
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Chỉ số cá nhân">
        {[
          {label:"Tài liệu",value:s.total_documents,detail:`${s.processed_documents} đã xử lý`,icon:"book" as const},
          {label:"Quiz hoàn thành",value:s.completed_quizzes,detail:`${s.total_questions_answered} câu đã làm`,icon:"graduation" as const},
          {label:"Tỷ lệ đúng",value:s.accuracy_percent,percent:true,detail:`${s.correct_answers} câu đúng`,icon:"check" as const},
          {label:"Điểm trung bình",value:s.average_quiz_score_percent,percent:true,detail:"Từ Quiz đã nộp",icon:"chart" as const},
        ].map(item=><article key={item.label} className="saas-card p-3.5 sm:p-4"><div className="flex items-center justify-between"><span className="text-xs font-medium text-muted dark:text-slate-400">{item.label}</span><span className="grid h-9 w-9 place-items-center rounded-xl bg-primary-soft text-violet-600 dark:bg-violet-500/10 dark:text-violet-300"><UiIcon name={item.icon} size={18}/></span></div><p className="mt-4 text-3xl font-bold tracking-tight text-fg dark:text-white"><CountUp value={item.value} decimals={item.percent ? 1 : 0} suffix={item.percent ? "%" : ""}/></p><p className="mt-2 text-xs text-muted dark:text-slate-400">{item.detail}</p></article>)}
      </section>
      <ActivityBento activity={report.activity} userId={user?.id}/>
      <PriorityReview documents={documents}/>
      <div className="edm-stagger grid gap-3 lg:grid-cols-3">
        <section className="saas-card min-w-0 p-3.5 sm:p-4 lg:col-span-2"><div className="flex items-start justify-between gap-3"><div><p className="section-eyebrow">Tuần này</p><h2 className="mt-1 text-lg font-bold tracking-tight text-fg dark:text-white">Tiến độ học tập</h2><p className="mt-1 text-xs text-muted dark:text-slate-400">Điểm Quiz đã hoàn thành trong 7 ngày qua</p></div><span className="rounded-full bg-primary-soft px-3 py-1.5 text-xs font-semibold text-primary dark:bg-violet-500/10 dark:text-violet-300">7 ngày</span></div><TrendChart scores={report.score_trend}/></section>
        <section className="saas-card flex flex-col p-3.5 sm:p-4"><div><p className="section-eyebrow">Tiếp tục học</p><h2 className="mt-1 text-lg font-bold tracking-tight text-fg dark:text-white">Tài liệu đang đọc</h2></div><div className="mt-3 flex-1 space-y-4">{activeReads.length===0?<EmptyState title="Chưa có tài liệu đọc dở" note="Mở một PDF, tiến độ đọc sẽ được lưu trên thiết bị này."/>:activeReads.map(item=>{
          const progressPct=Math.round(100*item.page/item.totalPages);
          return <Link href={`/documents/${encodeURIComponent(item.documentId)}`} key={item.documentId} className="block rounded-xl border border-line p-3 transition hover:border-violet-300 dark:border-slate-700"><div className="flex gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-danger-soft text-rose-600"><UiIcon name="file" size={20}/></span><div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-fg dark:text-slate-100">{docName(item.documentId)}</p><p className="mt-1 text-xs text-muted">Trang {item.page}/{item.totalPages} · {progressPct}%</p></div></div><MasteryBar value={progressPct/100} label={`Tiến độ đọc ${docName(item.documentId)}`}/></Link>;
        })}</div><p className="mt-4 text-[11px] text-muted">Tiến độ lưu trên trình duyệt hiện tại.</p><Link href="/documents" className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-violet-600 hover:underline">Mở thư viện <UiIcon name="arrow-right" size={15}/></Link></section>
        <section className="saas-card flex flex-col p-3.5 sm:p-4"><div className="flex items-start justify-between"><div><p className="section-eyebrow">Học nhanh</p><h2 className="mt-1 text-lg font-bold tracking-tight text-fg dark:text-white">Flashcard hôm nay</h2></div><UiIcon name="sparkles" size={22} className="text-violet-500"/></div>{!flashcard?<div className="mt-3 flex-1"><EmptyState title="Chưa có thẻ được gợi ý" note="Tạo flashcard đã qua kiểm tra từ tài liệu để học tại đây."/></div>:<>
          <button type="button" onClick={()=>setFlipped(v=>!v)} className="group mt-3 flex min-h-[160px] flex-1 flex-col items-center justify-center rounded-2xl border border-primary/20 bg-gradient-to-br from-violet-50 to-white p-4 text-center transition hover:shadow-md dark:border-violet-500/20 dark:from-violet-500/10 dark:to-slate-900" aria-label="Lật thẻ ghi nhớ"><span className="mb-3 rounded-full bg-surface px-3 py-1 text-[11px] font-semibold uppercase tracking-widest text-violet-600 dark:bg-slate-800">{flipped?"Mặt sau · Đáp án":"Mặt trước · Câu hỏi"}</span><p className="whitespace-pre-wrap text-base font-semibold leading-7 text-fg dark:text-white">{flipped?flashcard.data.back:flashcard.data.front}</p><span className="mt-4 text-xs font-medium text-violet-600">Nhấp để lật thẻ ↻</span></button>
          <p className="mt-3 truncate text-xs text-muted">Từ: {flashcard.name}</p>{flashcard.artifact.mode==="fixture_test"&&<p className="mt-1 text-[11px] text-amber-600">Học liệu thử nghiệm — đối chiếu PDF gốc.</p>}
        </>}</section>
        <section className="saas-card p-3.5 sm:p-4 lg:col-span-2"><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="section-eyebrow">Hoạt động gần đây</p><h2 className="mt-1 text-lg font-bold tracking-tight text-fg dark:text-white">Câu hỏi đã tìm trong tài liệu</h2></div><span className="text-[11px] text-muted">Lưu trên thiết bị này</span></div><div className="mt-3 space-y-2">{questions.length===0?<EmptyState title="Chưa có câu hỏi gần đây" note="Đặt câu hỏi ở trang đọc PDF để xem lại tại đây."/>:questions.slice(0,5).map((q,i)=><Link href={`/documents/${encodeURIComponent(q.documentId)}`} key={`${q.at}-${i}`} className="flex items-start gap-3 rounded-xl border border-line p-3 transition hover:border-violet-200 hover:bg-violet-50/50 dark:border-slate-800 dark:hover:bg-slate-800"><span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-primary-soft text-violet-600 dark:bg-violet-500/15"><UiIcon name="search" size={17}/></span><div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-fg dark:text-slate-100">{q.question}</p><p className="mt-1 truncate text-xs text-muted">{docName(q.documentId)} · {new Date(q.at).toLocaleString("vi-VN")}</p></div><UiIcon name="chevron-right" size={17} className="mt-2 text-muted"/></Link>)}</div></section>
      </div>
      <section className="saas-card grid gap-3 p-3.5 sm:p-4 md:grid-cols-3"><div className="md:col-span-1"><p className="section-eyebrow">Định hướng ôn tập</p><h2 className="mt-1 text-lg font-bold tracking-tight text-fg dark:text-white">Nắm vững kiến thức</h2><p className="mt-2 text-xs leading-6 text-muted">Dựa trên kết quả BKT từ những lần làm Quiz.</p></div><div className="md:col-span-2">{m.total===0?<EmptyState title="Chưa có dữ liệu BKT" note="Hoàn thành bài Quiz để xem mức độ nắm vững."/>:<><div className="flex h-3 overflow-hidden rounded-full bg-surface-2 dark:bg-slate-700"><span className="edm-distribution bg-rose-500" style={{width:`${100*m.weak/m.total}%`}}/><span className="edm-distribution bg-amber-400" style={{width:`${100*m.medium/m.total}%`}}/><span className="edm-distribution bg-violet-500" style={{width:`${100*m.strong/m.total}%`}}/></div><div className="mt-3 flex flex-wrap justify-between gap-3 text-xs text-muted dark:text-slate-300"><span>● Cần ôn: {m.weak}</span><span>● Đang học: {m.medium}</span><span>● Vững: {m.strong}</span></div><div className="mt-3 space-y-3">{report.focus_concepts.slice(0,4).map((c, i)=><div key={c.concept_id} className="flex items-center justify-between gap-2 text-xs"><span className="min-w-0 truncate font-semibold text-fg dark:text-slate-200">{readableConceptLabel(c.concept_id, i, conceptNames)}</span><span className="shrink-0 font-semibold text-violet-600">{Math.round(c.mastery*100)}%</span></div>)}</div></>}</div></section>
    </>}
  </div>;
}
export default function DashboardPage(){ return <AuthGuard><DashboardContent/></AuthGuard>; }
