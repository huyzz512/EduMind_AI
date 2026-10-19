import Link from "next/link";
import { UiIcon } from "@/components/ui-icon";

const features = [
  { icon: "file" as const, n: "01", title: "Thư viện tài liệu", desc: "Lưu trữ và quản lý giáo trình PDF trong không gian học tập của riêng bạn.", tone: "bg-sky-50 text-sky-700" },
  { icon: "sparkles" as const, n: "02", title: "Học liệu thông minh", desc: "Ôn lại kiến thức bằng tóm tắt, thẻ ghi nhớ và sơ đồ tư duy.", tone: "bg-violet-50 text-violet-700" },
  { icon: "graduation" as const, n: "03", title: "Luyện tập & tiến bộ", desc: "Làm bài trắc nghiệm, xem kết quả và theo dõi mức độ tiếp thu.", tone: "bg-emerald-50 text-emerald-700" },
];

export default function HomePage() {
  return <div className="space-y-10 sm:space-y-14">
    <section className="relative isolate overflow-hidden rounded-[34px] bg-gradient-to-br from-[#18152e] via-[#332263] to-[#6240b8] px-6 py-12 text-white shadow-2xl shadow-violet-900/10 sm:px-12 sm:py-16 lg:px-16 lg:py-20">
      <div aria-hidden="true" className="pointer-events-none absolute -right-28 -top-44 h-[540px] w-[540px] rounded-full border border-white/10 bg-white/[.045]" />
      <div aria-hidden="true" className="pointer-events-none absolute -right-10 top-8 h-[380px] w-[380px] rounded-full border border-white/10" />
      <div aria-hidden="true" className="pointer-events-none absolute -bottom-48 right-44 h-[380px] w-[380px] rounded-full bg-violet-300/20 blur-3xl" />
      <div className="relative grid items-center gap-10 lg:grid-cols-5">
        <div className="space-y-7 lg:col-span-3">
          <span className="inline-flex items-center gap-2 rounded-full border border-violet-200/25 bg-white/10 px-4 py-2 text-xs font-bold uppercase tracking-[.12em] text-violet-100"><UiIcon name="sparkles" size={16}/> Học tập theo cách của bạn</span>
          <div className="space-y-4"><h1 className="max-w-3xl text-4xl font-bold leading-[1.13] tracking-tight sm:text-5xl lg:text-[3.55rem]">Biến tài liệu thành <span className="text-[#ddd6fe]">kiến thức dễ nhớ.</span></h1>
          <p className="max-w-xl text-base leading-8 text-slate-200 sm:text-lg">Tải lên tài liệu PDF, khám phá nội dung trọng tâm, luyện tập kiến thức và theo dõi hành trình tiến bộ — tất cả trong một không gian học tập.</p></div>
          <div className="flex flex-wrap gap-3"><Link href="/register" className="inline-flex items-center gap-2 rounded-2xl bg-white px-6 py-3.5 font-bold text-navy shadow-xl transition hover:-translate-y-1 hover:shadow-2xl">Bắt đầu học ngay <UiIcon name="arrow-right" size={19}/></Link><Link href="/login" className="inline-flex items-center gap-2 rounded-2xl border border-white/30 bg-white/10 px-6 py-3.5 font-semibold text-white transition hover:bg-white/20">Đăng nhập</Link></div>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-violet-100/90"><span className="inline-flex items-center gap-2"><UiIcon name="check" size={16}/> Tài liệu cá nhân</span><span className="inline-flex items-center gap-2"><UiIcon name="check" size={16}/> Tóm tắt & flashcards</span><span className="inline-flex items-center gap-2"><UiIcon name="check" size={16}/> Theo dõi kết quả</span></div>
        </div>
        <div className="relative mx-auto hidden w-full max-w-sm lg:col-span-2 lg:block" aria-hidden="true">
          <div className="rotate-3 rounded-[28px] border border-white/20 bg-white/10 p-5 shadow-2xl backdrop-blur-lg">
            <div className="rounded-2xl bg-white p-5 text-navy shadow-xl"><div className="mb-5 flex items-center justify-between"><div className="flex items-center gap-3"><span className="icon-tile"><UiIcon name="book" size={22}/></span><div><p className="text-sm font-bold">Hành trình học tập</p><p className="text-xs text-slate-500">Không gian kiến thức của bạn</p></div></div><UiIcon name="sparkles" className="text-violet-600"/></div>
              <div className="space-y-3"><div className="flex items-center gap-3 rounded-xl bg-slate-50 p-3"><UiIcon name="file" className="text-sky-600"/><div className="flex-1"><div className="h-2 w-3/5 rounded bg-slate-300"/><div className="mt-2 h-1.5 w-2/5 rounded bg-slate-200"/></div><UiIcon name="check" size={16} className="text-violet-600"/></div><div className="flex items-center gap-3 rounded-xl bg-violet-50 p-3"><UiIcon name="brain" className="text-violet-600"/><div className="flex-1"><p className="text-xs font-bold text-violet-900">Ghi nhớ kiến thức</p><div className="mt-2 h-1.5 w-4/5 rounded-full bg-violet-100"><div className="h-full w-2/3 rounded-full bg-violet-500"/></div></div></div><div className="grid grid-cols-2 gap-3"><div className="rounded-xl bg-slate-50 p-3"><UiIcon name="chart" className="text-violet-600"/><div className="mt-2 h-2 w-4/5 rounded bg-slate-200"/></div><div className="rounded-xl bg-slate-50 p-3"><UiIcon name="award" className="text-amber-600"/><div className="mt-2 h-2 w-4/5 rounded bg-slate-200"/></div></div></div>
            </div>
          </div>
        </div>
      </div>
    </section>
    <section className="space-y-6"><div className="text-center"><p className="section-eyebrow">Tất cả trong một nền tảng</p><h2 className="mt-3 text-3xl font-bold tracking-tight text-navy sm:text-4xl">Mỗi tài liệu là một cơ hội học tốt hơn</h2><p className="mx-auto mt-3 max-w-2xl text-slate-600">Từ lưu trữ tài liệu đến luyện tập và theo dõi tiến bộ, EduMind giúp bạn duy trì nhịp học mỗi ngày.</p></div>
      <div className="grid gap-5 md:grid-cols-3">{features.map(feature => <article key={feature.n} className="group panel transition duration-300 hover:-translate-y-1 hover:border-violet-200 hover:shadow-xl"><div className="mb-7 flex items-start justify-between"><span className={`grid h-14 w-14 place-items-center rounded-2xl ${feature.tone}`}><UiIcon name={feature.icon} size={27}/></span><span className="text-xs font-bold tracking-widest text-slate-300">{feature.n}</span></div><h3 className="text-xl font-bold text-navy">{feature.title}</h3><p className="mt-3 text-sm leading-7 text-slate-600">{feature.desc}</p></article>)}</div>
    </section>
    <section className="flex flex-wrap items-center justify-between gap-6 rounded-[28px] border border-violet-100 bg-gradient-to-r from-violet-50 to-white px-7 py-8 sm:px-10"><div><p className="section-eyebrow">Bắt đầu từ hôm nay</p><h2 className="mt-2 text-2xl font-bold text-navy">Sẵn sàng học tập hiệu quả hơn?</h2><p className="mt-2 text-sm text-slate-600">Xây dựng thư viện kiến thức của riêng bạn chỉ trong vài phút.</p></div><Link className="btn-primary" href="/register">Tạo tài khoản <UiIcon name="arrow-right" size={17}/></Link></section>
  </div>;
}
