"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { StatusBadge } from "@/components/status-badge";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { api } from "@/lib/api";
import type { DocumentItem, StudentDashboard } from "@/lib/types";

const features = [
  { icon: "file" as const, n: "01", title: "Thư viện tài liệu", desc: "Lưu trữ và quản lý giáo trình PDF trong không gian học tập của riêng bạn.", tone: "bg-info-soft text-info" },
  { icon: "sparkles" as const, n: "02", title: "Học liệu thông minh", desc: "Ôn lại kiến thức bằng tóm tắt, thẻ ghi nhớ và sơ đồ tư duy.", tone: "bg-primary-soft text-primary" },
  { icon: "graduation" as const, n: "03", title: "Luyện tập & tiến bộ", desc: "Làm bài trắc nghiệm, xem kết quả và theo dõi mức độ tiếp thu.", tone: "bg-success-soft text-success" },
];

const workflow = [
  { icon: "upload" as const, title: "Tải giáo trình PDF", desc: "Tải tài liệu vào thư viện cá nhân; kiểm tra tình trạng trích xuất văn bản." },
  { icon: "shield" as const, title: "AI trích xuất & kiểm định", desc: "Hệ thống tìm nội dung nguồn và kiểm tra bằng chứng trước khi sử dụng." },
  { icon: "layers" as const, title: "Tạo học liệu có nguồn", desc: "Học với tóm tắt, thẻ ghi nhớ và sơ đồ tư duy; nội dung chưa đạt được gắn nhãn rõ ràng." },
  { icon: "chart" as const, title: "Luyện tập & theo dõi", desc: "Làm trắc nghiệm, xem kết quả và độ nắm vững dựa trên dữ liệu học thật." },
];

function GuestHome() {
  return <div className="space-y-11 sm:space-y-16">
    <section className="edm-hero relative isolate overflow-hidden rounded-[26px] px-6 py-10 text-white sm:px-10 sm:py-14 lg:px-14 lg:py-16">
      <div aria-hidden="true" className="edm-hero-orbit pointer-events-none absolute -right-24 -top-40 h-[420px] w-[420px] rounded-full"/>
      <div className="relative grid items-center gap-10 lg:grid-cols-[minmax(0,1.3fr)_minmax(280px,.7fr)]">
        <div className="max-w-2xl space-y-6">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/10 px-3 py-1.5 text-xs font-semibold tracking-wide"><UiIcon name="sparkles" size={15}/> Học tập dựa trên tài liệu của bạn</span>
          <h1 className="max-w-[18ch] text-[clamp(2rem,4vw,3rem)] font-bold leading-[1.2] tracking-tight">Từ giáo trình PDF đến học liệu dễ hiểu, có nguồn.</h1>
          <p className="max-w-[62ch] text-[15px] leading-8 text-violet-100 sm:text-base">EduMind AI hỗ trợ trích xuất kiến thức, kiểm tra bằng chứng, tạo tóm tắt và sơ đồ tư duy, rồi cá nhân hóa luyện tập theo kết quả của bạn.</p>
          <div className="flex flex-wrap gap-3"><Link href="/register" className="edm-hero-cta inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-bold text-[#352071] hover:bg-violet-100">Bắt đầu với PDF <UiIcon name="arrow-right" size={17}/></Link><Link href="/login" className="inline-flex min-h-11 items-center justify-center rounded-xl border border-white/45 px-5 py-3 text-sm font-semibold text-white hover:bg-white/10">Đã có tài khoản</Link></div>
          <p className="text-xs leading-6 text-violet-100">Nội dung AI tạo ra được hiển thị kèm trạng thái kiểm định, không thay thế tài liệu gốc.</p>
        </div>
        <div aria-hidden="true" className="hidden lg:block">
          <div className="rotate-[2deg] rounded-[22px] border border-white/20 bg-white/10 p-4 backdrop-blur-sm">
            <div className="rounded-2xl bg-white p-5 text-slate-900 shadow-lg">
              <div className="flex items-center gap-3 border-b border-slate-200 pb-4"><span className="grid h-10 w-10 place-items-center rounded-xl bg-violet-100 text-violet-700"><UiIcon name="file" size={20}/></span><div><p className="text-sm font-bold">Một tài liệu, nhiều cách học</p><p className="text-xs text-slate-600">Quy trình minh họa</p></div></div>
              <div className="mt-4 space-y-2">{["Đọc PDF và xem đoạn nguồn", "Tóm tắt / Sơ đồ tư duy", "Quiz và theo dõi kiến thức"].map((step,i)=><div key={step} className="flex items-center gap-3 rounded-xl bg-slate-50 px-3 py-3 text-sm"><span className="grid h-8 w-8 place-items-center rounded-lg bg-violet-100 font-bold text-violet-700">{i+1}</span><span className="font-medium">{step}</span></div>)}</div>
            </div>
          </div>
        </div>
      </div>
    </section>
    <section aria-labelledby="how-it-works" className="space-y-6">
      <div className="max-w-2xl"><p className="section-eyebrow">Quy trình minh bạch</p><h2 id="how-it-works" className="mt-2 text-2xl font-bold tracking-tight text-fg sm:text-3xl">EduMind AI hoạt động như thế nào?</h2><p className="mt-3 text-sm leading-7 text-muted">Bốn bước từ dữ liệu đầu vào đến luyện tập. Trạng thái chất lượng học liệu luôn được thể hiện rõ ràng.</p></div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{workflow.map((step,i)=><article key={step.title} className="edm-enter edm-process-card"><div className="mb-5 flex items-center justify-between"><span className="icon-tile"><UiIcon name={step.icon} size={21}/></span><span className="text-xs font-bold tabular-nums text-muted">{String(i+1).padStart(2,"0")} / 04</span></div><h3 className="text-base font-bold leading-6 text-fg">{step.title}</h3><p className="mt-2 text-sm leading-7 text-muted">{step.desc}</p></article>)}</div>
    </section>
    <section className="space-y-6"><div className="max-w-2xl"><p className="section-eyebrow">Bộ công cụ học tập</p><h2 className="mt-2 text-2xl font-bold tracking-tight text-fg sm:text-3xl">Học theo cách phù hợp với bạn</h2></div><div className="grid gap-4 md:grid-cols-3">{features.map(feature=><article key={feature.n} className="edm-enter edm-feature-card"><span className={`mb-5 grid h-12 w-12 place-items-center rounded-xl ${feature.tone}`}><UiIcon name={feature.icon} size={23}/></span><h3 className="text-lg font-bold text-fg">{feature.title}</h3><p className="mt-2 text-sm leading-7 text-muted">{feature.desc}</p></article>)}</div></section>
    <section className="flex flex-wrap items-center justify-between gap-5 rounded-[22px] border border-primary/20 bg-primary-soft px-6 py-7 sm:px-9"><div className="max-w-[65ch]"><h2 className="text-xl font-bold text-fg sm:text-2xl">Bắt đầu từ tài liệu bạn đang học</h2><p className="mt-2 text-sm leading-7 text-muted">Tạo tài khoản và tải một PDF để khám phá các công cụ học tập có đối chiếu nguồn.</p></div><Link className="btn-primary" href="/register">Tạo tài khoản <UiIcon name="arrow-right" size={17}/></Link></section>
  </div>;
}

function MemberHome({ token, name }: {token: string; name: string}) {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [stats, setStats] = useState<StudentDashboard | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setBusy(true);
    void Promise.allSettled([api.listDocuments(token, controller.signal), api.studentDashboard(token, controller.signal)]).then(results => {
      if (controller.signal.aborted) return;
      if (results[0].status === "fulfilled") setDocs(results[0].value);
      if (results[1].status === "fulfilled") setStats(results[1].value);
      if (results.every(result => result.status === "rejected")) setError("Không tải được dữ liệu học tập. Hãy thử lại sau.");
      setBusy(false);
    });
    return () => controller.abort();
  }, [token]);
  const ready = docs.filter(doc=>doc.status === "processed" || doc.status === "completed");
  return <div className="space-y-7 sm:space-y-9">
    <section className="relative overflow-hidden rounded-[30px] bg-gradient-to-r from-violet-700 via-violet-600 to-indigo-700 px-6 py-9 text-white shadow-lg sm:px-10 sm:py-12">
      <div aria-hidden="true" className="absolute -right-12 -top-28 h-80 w-80 rounded-full border border-white/20 bg-surface/5"/>
      <div className="relative max-w-3xl"><span className="inline-flex items-center gap-2 rounded-full bg-surface/15 px-3 py-1.5 text-xs font-semibold text-violet-50"><UiIcon name="sparkles" size={16}/> Không gian học tập cá nhân</span><h1 className="mt-5 text-3xl font-bold leading-tight sm:text-4xl">Chào mừng trở lại, {name}!</h1><p className="mt-3 max-w-xl text-sm leading-7 text-violet-50 sm:text-base">Tiếp tục đọc tài liệu, tạo học liệu và luyện tập đúng tiến độ của bạn.</p><div className="mt-6 flex flex-wrap gap-3"><Link href="/documents" className="inline-flex items-center gap-2 rounded-xl bg-surface px-5 py-3 text-sm font-bold text-primary shadow-sm hover:bg-violet-50"><UiIcon name="book" size={17}/> Mở thư viện</Link><Link href="/dashboard" className="inline-flex items-center gap-2 rounded-xl border border-white/50 bg-surface/10 px-5 py-3 text-sm font-semibold text-white hover:bg-white/20"><UiIcon name="chart" size={17}/> Xem tiến độ</Link></div></div>
    </section>
    <section aria-label="Tổng quan cá nhân" className="grid gap-4 sm:grid-cols-3">
      {[{name:"Tài liệu của bạn",value:busy?"…":stats?.summary.total_documents ?? docs.length,icon:"file" as const}, {name:"Bài Quiz đã nộp",value:busy?"…":stats?.summary.completed_quizzes ?? "—",icon:"graduation" as const}, {name:"Tỷ lệ trả lời đúng",value:busy?"…":stats?.summary.accuracy_percent == null?"Chưa có":`${stats?.summary.accuracy_percent}%`,icon:"chart" as const}].map(card=><article key={card.name} className="panel flex items-center justify-between gap-3"><div><p className="text-sm font-medium text-muted dark:text-slate-300">{card.name}</p><p className="mt-2 text-2xl font-bold text-fg dark:text-white">{card.value}</p></div><span className="icon-tile"><UiIcon name={card.icon} size={22}/></span></article>)}
    </section>
    {error && <p role="alert" className="soft-note">{error}</p>}
    <section className="grid gap-6 lg:grid-cols-3">
      <div className="panel space-y-4 lg:col-span-2"><div className="flex items-center justify-between gap-3"><div><h2 className="section-title">Tài liệu gần đây</h2><p className="mt-1 text-sm text-muted dark:text-slate-300">Mở tài liệu đã tải lên để tiếp tục học.</p></div><Link href="/documents" className="text-sm font-bold text-primary hover:underline dark:text-violet-300">Xem tất cả</Link></div>
        {docs.length ? <div className="edm-stagger grid gap-3">{docs.slice(0,4).map(doc=><Link key={doc.id} href={`/documents/${encodeURIComponent(doc.id)}`} className="group flex items-center gap-3 rounded-xl border border-line bg-surface-2/70 p-4 transition hover:border-violet-300 hover:bg-violet-50 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700"><span className="icon-tile !h-10 !w-10"><UiIcon name="file" size={19}/></span><span className="min-w-0 flex-1 truncate text-sm font-semibold text-fg dark:text-slate-100">{doc.original_filename}</span><StatusBadge status={doc.status}/><UiIcon name="chevron-right" size={17} className="text-muted"/></Link>)}</div> : <div className="empty-state"><p className="font-semibold text-fg dark:text-slate-100">{busy?"Đang tải tài liệu...":"Chưa có tài liệu sẵn sàng"}</p><p className="mt-2 text-sm text-muted dark:text-slate-300">Hãy tải PDF đầu tiên hoặc chờ tài liệu xử lý xong.</p></div>}
      </div>
      <div className="panel space-y-4"><h2 className="section-title">Học tiếp theo cách của bạn</h2><p className="text-sm leading-7 text-muted dark:text-slate-300">Chọn một tài liệu để đọc và sử dụng từng chức năng tại trang riêng, tránh nội dung dồn trên một màn hình.</p><div className="grid gap-3">{[{label:"Đọc tài liệu & hỏi đáp",icon:"book" as const,section:""},{label:"Tóm tắt kiến thức",icon:"file" as const,section:"summary"},{label:"Thẻ ghi nhớ",icon:"bookmark" as const,section:"flashcards"},{label:"Sơ đồ tư duy",icon:"layers" as const,section:"mindmap"},{label:"Luyện tập Quiz",icon:"graduation" as const,section:"quiz"}].map(item=><Link key={item.label} href={ready[0]?`/documents/${encodeURIComponent(ready[0].id)}${item.section?`/${item.section}`:""}`:"/documents"} className="flex items-center gap-3 rounded-xl border border-line px-3 py-3 text-sm font-semibold text-fg transition hover:border-violet-300 hover:bg-violet-50 dark:border-slate-700 dark:text-slate-100 dark:hover:bg-slate-800"><UiIcon name={item.icon} size={18} className="text-violet-600 dark:text-violet-300"/>{item.label}<UiIcon name="chevron-right" size={15} className="ml-auto text-muted"/></Link>)}</div></div>
    </section>
  </div>;
}

export default function HomePage() {
  const { user, token, initializing } = useAuth();
  if (initializing) return <section className="panel py-12 text-center text-muted dark:text-slate-300">Đang tải không gian học tập...</section>;
  if (token && user) return <MemberHome token={token} name={user.full_name?.trim() || "bạn"}/>;
  return <GuestHome/>;
}
