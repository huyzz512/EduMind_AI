import Link from "next/link";

export default function HomePage() {
  return (
    <div className="space-y-10">
      <section className="relative overflow-hidden rounded-[2rem] bg-navy px-6 py-12 text-white sm:px-12 sm:py-16">
        <div className="pointer-events-none absolute -right-20 -top-24 h-80 w-80 rounded-full bg-teal-400/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-28 right-20 h-64 w-64 rounded-full bg-sky-300/15 blur-3xl" />
        <div className="relative max-w-2xl space-y-6">
          <span className="inline-block rounded-full border border-teal-200/30 bg-teal-200/10 px-4 py-1.5 text-sm text-teal-100">Trợ lý học tập từ tài liệu PDF</span>
          <h1 className="text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">Tài liệu của bạn.<br/><span className="text-teal-300">Kiến thức dễ tiếp cận hơn.</span></h1>
          <p className="max-w-xl text-base leading-relaxed text-slate-200">Tải PDF lên, theo dõi xử lý và đọc lại nội dung từng trang hoặc từng đoạn kiến thức. Đây là giao diện nền tảng để tiếp tục tích hợp RAG, quiz và gợi ý ôn tập.</p>
          <div className="flex flex-wrap gap-3">
            <Link href="/register" className="rounded-xl bg-teal-300 px-6 py-3 font-bold text-navy hover:bg-teal-200">Bắt đầu miễn phí →</Link>
            <Link href="/login" className="rounded-xl border border-white/30 px-6 py-3 font-semibold text-white hover:bg-white/10">Đã có tài khoản</Link>
          </div>
        </div>
      </section>
      <section className="grid gap-4 md:grid-cols-3">
        {[
          { no: "01", title: "Lưu trữ tài liệu", desc: "Quản lý các PDF của tài khoản và kiểm soát quyền truy cập riêng tư." },
          { no: "02", title: "Theo dõi xử lý", desc: "Biết tài liệu đang chờ, xử lý xong hay cần bổ sung OCR." },
          { no: "03", title: "Xem nguồn kiến thức", desc: "Kiểm tra text theo trang, chunks và thông tin truy xuất về nguồn PDF." },
        ].map((item) => (
          <article key={item.no} className="panel space-y-3">
            <span className="text-sm font-extrabold text-teal-700">{item.no}</span>
            <h2 className="text-xl font-bold text-navy">{item.title}</h2>
            <p className="text-sm leading-6 text-slate-600">{item.desc}</p>
          </article>
        ))}
      </section>
    </div>
  );
}
