"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { StatusBadge } from "@/components/status-badge";
import { api } from "@/lib/api";
import type { DocumentItem, StudentDashboard } from "@/lib/types";

const features = [
  { icon: "file" as const, n: "01", title: "Thư viện tài liệu", desc: "Lưu trữ và quản lý giáo trình PDF trong không gian học tập của riêng bạn.", tone: "bg-sky-50 text-sky-700" },
  { icon: "sparkles" as const, n: "02", title: "Học liệu thông minh", desc: "Ôn lại kiến thức bằng tóm tắt, thẻ ghi nhớ và sơ đồ tư duy.", tone: "bg-violet-50 text-violet-700" },
  { icon: "graduation" as const, n: "03", title: "Luyện tập & tiến bộ", desc: "Làm bài trắc nghiệm, xem kết quả và theo dõi mức độ tiếp thu.", tone: "bg-emerald-50 text-emerald-700" },
];

function GuestHome() {
  return <div className="space-y-10 sm:space-y-14">
    <section className="relative isolate overflow-hidden rounded-[34px] bg-gradient-to-br from-[#18152e] via-[#332263] to-[#6240b8] px-6 py-12 text-white shadow-2xl shadow-violet-900/10 sm:px-12 sm:py-16 lg:px-16 lg:py-20">
      <div aria-hidden="true" className="pointer-events-none absolute -right-28 -top-44 h-[540px] w-[540px] rounded-full border border-white/10 bg-white/[.045]"/>
      <div aria-hidden="true" className="pointer-events-none absolute -right-10 top-8 h-[380px] w-[380px] rounded-full border border-white/10"/>
      <div className="relative grid items-center gap-10 lg:grid-cols-5">
        <div className="space-y-7 lg:col-span-3">
          <span className="inline-flex items-center gap-2 rounded-full border border-violet-200/25 bg-white/10 px-4 py-2 text-xs font-bold uppercase tracking-[.12em] text-violet-100"><UiIcon name="sparkles" size={16}/> Học tập theo cách của bạn</span>
          <div className="space-y-4"><h1 className="max-w-3xl text-4xl font-bold leading-[1.13] tracking-tight sm:text-5xl lg:text-[3.55rem]">Biến tài liệu thành <span className="text-[#ddd6fe]">kiến thức dễ nhớ.</span></h1><p className="max-w-xl text-base leading-8 text-slate-200 sm:text-lg">Tải lên tài liệu PDF, khám phá nội dung trọng tâm, luyện tập kiến thức và theo dõi hành trình tiến bộ — tất cả trong một không gian học tập.</p></div>
          <div className="flex flex-wrap gap-3"><Link href="/register" className="inline-flex items-center gap-2 rounded-2xl bg-white px-6 py-3.5 font-bold text-slate-900 shadow-xl transition hover:-translate-y-1 hover:shadow-2xl">Bắt đầu học ngay <UiIcon name="arrow-right" size={19}/></Link><Link href="/login" className="inline-flex items-center gap-2 rounded-2xl border border-white/30 bg-white/10 px-6 py-3.5 font-semibold text-white transition hover:bg-white/20">Đăng nhập</Link></div>
          <p className="text-xs font-medium text-violet-100/90">Tài liệu cá nhân · Tóm tắt & thẻ ghi nhớ · Theo dõi kết quả</p>
        </div>
        <div className="relative mx-auto hidden w-full max-w-sm lg:col-span-2 lg:block" aria-hidden="true"><div className="rotate-3 rounded-[28px] border border-white/20 bg-white/10 p-5 shadow-2xl backdrop-blur-lg"><div className="rounded-2xl bg-white p-6 text-slate-900 shadow-xl"><div className="flex items-center gap-3"><UiIcon name="book" className="text-violet-600" size={32}/><div><p className="font-bold">Hành trình học tập</p><p className="text-xs text-slate-500">Không gian kiến thức của bạn</p></div></div><div className="mt-6 space-y-3">{["Đọc tài liệu", "Ghi nhớ ý chính", "Luyện tập kiến thức"].map((value,i)=><div key={value} className="flex items-center gap-3 rounded-xl bg-slate-50 p-3 text-sm font-medium"><span className="grid h-8 w-8 place-items-center rounded-lg bg-violet-100 text-violet-700">{i+1}</span>{value}<UiIcon name="check" size={15} className="ml-auto text-violet-600"/></div>)}</div></div></div></div>
      </div>
    </section>
    <section className="space-y-6"><div className="text-center"><p className="section-eyebrow">Tất cả trong một nền tảng</p><h2 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-4xl">Mỗi tài liệu là một cơ hội học tốt hơn</h2><p className="mx-auto mt-3 max-w-2xl text-slate-600 dark:text-slate-300">Từ lưu trữ tài liệu đến luyện tập và theo dõi tiến bộ, EduMind giúp bạn duy trì nhịp học mỗi ngày.</p></div><div className="grid gap-5 md:grid-cols-3">{features.map(feature=><article key={feature.n} className="panel group transition duration-300 hover:-translate-y-1 hover:border-violet-200 hover:shadow-xl"><div className="mb-7 flex items-start justify-between"><span className={`grid h-14 w-14 place-items-center rounded-2xl ${feature.tone}`}><UiIcon name={feature.icon} size={27}/></span><span className="text-xs font-bold tracking-widest text-slate-400">{feature.n}</span></div><h3 className="text-xl font-bold text-slate-900 dark:text-white">{feature.title}</h3><p className="mt-3 text-sm leading-7 text-slate-600 dark:text-slate-300">{feature.desc}</p></article>)}</div></section>
    <section className="flex flex-wrap items-center justify-between gap-6 rounded-[28px] border border-violet-200 bg-violet-50 px-7 py-8 dark:border-violet-500/30 dark:bg-violet-950/30 sm:px-10"><div><p className="section-eyebrow">Bắt đầu từ hôm nay</p><h2 className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">Sẵn sàng học tập hiệu quả hơn?</h2><p className="mt-2 text-sm text-slate-700 dark:text-slate-300">Xây dựng thư viện kiến thức của riêng bạn chỉ trong vài phút.</p></div><Link className="btn-primary" href="/register">Tạo tài khoản <UiIcon name="arrow-right" size={17}/></Link></section>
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
      <div aria-hidden="true" className="absolute -right-12 -top-28 h-80 w-80 rounded-full border border-white/20 bg-white/5"/>
      <div className="relative max-w-3xl"><span className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1.5 text-xs font-semibold text-violet-50"><UiIcon name="sparkles" size={16}/> Không gian học tập cá nhân</span><h1 className="mt-5 text-3xl font-bold leading-tight sm:text-4xl">Chào mừng trở lại, {name}!</h1><p className="mt-3 max-w-xl text-sm leading-7 text-violet-50 sm:text-base">Tiếp tục đọc tài liệu, tạo học liệu và luyện tập đúng tiến độ của bạn.</p><div className="mt-6 flex flex-wrap gap-3"><Link href="/documents" className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-bold text-violet-800 shadow-sm hover:bg-violet-50"><UiIcon name="book" size={17}/> Mở thư viện</Link><Link href="/dashboard" className="inline-flex items-center gap-2 rounded-xl border border-white/50 bg-white/10 px-5 py-3 text-sm font-semibold text-white hover:bg-white/20"><UiIcon name="chart" size={17}/> Xem tiến độ</Link></div></div>
    </section>
    <section aria-label="Tổng quan cá nhân" className="grid gap-4 sm:grid-cols-3">
      {[{name:"Tài liệu của bạn",value:busy?"…":stats?.summary.total_documents ?? docs.length,icon:"file" as const}, {name:"Bài Quiz đã nộp",value:busy?"…":stats?.summary.completed_quizzes ?? "—",icon:"graduation" as const}, {name:"Tỷ lệ trả lời đúng",value:busy?"…":stats?.summary.accuracy_percent == null?"Chưa có":`${stats?.summary.accuracy_percent}%`,icon:"chart" as const}].map(card=><article key={card.name} className="panel flex items-center justify-between gap-3"><div><p className="text-sm font-medium text-slate-600 dark:text-slate-300">{card.name}</p><p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">{card.value}</p></div><span className="icon-tile"><UiIcon name={card.icon} size={22}/></span></article>)}
    </section>
    {error && <p role="alert" className="soft-note">{error}</p>}
    <section className="grid gap-6 lg:grid-cols-3">
      <div className="panel space-y-4 lg:col-span-2"><div className="flex items-center justify-between gap-3"><div><h2 className="section-title">Tài liệu gần đây</h2><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Mở tài liệu đã tải lên để tiếp tục học.</p></div><Link href="/documents" className="text-sm font-bold text-violet-700 hover:underline dark:text-violet-300">Xem tất cả</Link></div>
        {docs.length ? <div className="grid gap-3">{docs.slice(0,4).map(doc=><Link key={doc.id} href={`/documents/${encodeURIComponent(doc.id)}`} className="group flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 transition hover:border-violet-300 hover:bg-violet-50 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700"><span className="icon-tile !h-10 !w-10"><UiIcon name="file" size={19}/></span><span className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-800 dark:text-slate-100">{doc.original_filename}</span><StatusBadge status={doc.status}/><UiIcon name="chevron-right" size={17} className="text-slate-500"/></Link>)}</div> : <div className="empty-state"><p className="font-semibold text-slate-700 dark:text-slate-100">{busy?"Đang tải tài liệu...":"Chưa có tài liệu sẵn sàng"}</p><p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Hãy tải PDF đầu tiên hoặc chờ tài liệu xử lý xong.</p></div>}
      </div>
      <div className="panel space-y-4"><h2 className="section-title">Học tiếp theo cách của bạn</h2><p className="text-sm leading-7 text-slate-600 dark:text-slate-300">Chọn một tài liệu để đọc và sử dụng từng chức năng tại trang riêng, tránh nội dung dồn trên một màn hình.</p><div className="grid gap-3">{[{label:"Đọc tài liệu & hỏi đáp",icon:"book" as const,section:""},{label:"Tóm tắt kiến thức",icon:"file" as const,section:"summary"},{label:"Thẻ ghi nhớ",icon:"bookmark" as const,section:"flashcards"},{label:"Sơ đồ tư duy",icon:"layers" as const,section:"mindmap"},{label:"Luyện tập Quiz",icon:"graduation" as const,section:"quiz"}].map(item=><Link key={item.label} href={ready[0]?`/documents/${encodeURIComponent(ready[0].id)}${item.section?`/${item.section}`:""}`:"/documents"} className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-3 text-sm font-semibold text-slate-700 transition hover:border-violet-300 hover:bg-violet-50 dark:border-slate-700 dark:text-slate-100 dark:hover:bg-slate-800"><UiIcon name={item.icon} size={18} className="text-violet-600 dark:text-violet-300"/>{item.label}<UiIcon name="chevron-right" size={15} className="ml-auto text-slate-400"/></Link>)}</div></div>
    </section>
  </div>;
}

export default function HomePage() {
  const { user, token, initializing } = useAuth();
  if (initializing) return <section className="panel py-12 text-center text-slate-600 dark:text-slate-300">Đang tải không gian học tập...</section>;
  if (token && user) return <MemberHome token={token} name={user.full_name?.trim() || "bạn"}/>;
  return <GuestHome/>;
}
