"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";
import { UiIcon } from "@/components/ui-icon";

export default function LoginPage() {
  const router = useRouter();
  const { token, signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [passwordUpdated,setPasswordUpdated]=useState(false);
  useEffect(()=>{setPasswordUpdated(new URLSearchParams(window.location.search).get("password")==="updated");},[]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { if (token) router.replace("/documents"); }, [router, token]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await signIn(email.trim(), password);
      // Next client navigation preserves AuthProvider state (F5 does not).
      router.replace("/documents");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng nhập thất bại.");
    } finally { setLoading(false); }
  }

  return (
    <section className="edm-auth-layout mx-auto grid max-w-5xl overflow-hidden rounded-[24px] border border-line bg-surface shadow-panel lg:grid-cols-2">
      <div className="relative hidden min-h-[565px] flex-col justify-between overflow-hidden edm-auth-aside p-10 text-white lg:flex">
        <div aria-hidden className="pointer-events-none absolute -right-32 top-20 h-96 w-96 rounded-full border border-white/10 bg-surface/[.06]"/>
        <span className="relative inline-flex items-center gap-2 text-sm font-bold text-violet-100"><UiIcon name="sparkles" size={18}/> KHÔNG GIAN HỌC TẬP</span>
        <div className="relative space-y-5"><span className="grid h-16 w-16 place-items-center rounded-[20px] border border-white/20 bg-surface/10"><UiIcon name="brain" size={35}/></span><h2 className="text-4xl font-bold leading-tight tracking-tight">Chào mừng bạn<br/>trở lại!</h2><p className="max-w-xs leading-8 text-violet-50/85">Tiếp tục học từ tài liệu, ôn tập kiến thức và theo dõi tiến bộ mỗi ngày.</p></div>
        <p className="relative text-xs text-violet-100/70">EduMind AI · Học tập thông minh hơn</p>
      </div>
      <div className="flex flex-col justify-center px-6 py-12 sm:px-12 lg:py-16">
        <div className="mb-9"><p className="section-eyebrow">Rất vui được gặp lại</p><h1 className="mt-3 text-3xl font-bold text-fg sm:text-4xl">Đăng nhập</h1><p className="mt-3 text-sm leading-6 text-muted">Nhập thông tin tài khoản để tiếp tục hành trình học tập.</p></div>
        {passwordUpdated&&<p role="status" className="soft-note mb-4 text-success">Đã đổi mật khẩu và thu hồi các phiên cũ. Hãy đăng nhập bằng mật khẩu mới.</p>}
        <form onSubmit={handleSubmit} className="space-y-5">
          <ErrorMessage message={error}/>
          <div><label htmlFor="email" className="input-label">Địa chỉ email</label><input id="email" className="input-field" type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="tenban@example.com" /></div>
          <div><label htmlFor="password" className="input-label">Mật khẩu</label><div className="edm-field-shell relative"><input id="password" className="input-field pr-20" type={showPassword ? "text" : "password"} autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)} placeholder="Nhập mật khẩu" /><button type="button" aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"} aria-pressed={showPassword} onClick={() => setShowPassword(v => !v)} className="absolute inset-y-1 right-2 min-w-14 rounded-lg px-2 text-xs font-semibold text-primary hover:bg-primary-soft">{showPassword ? "Ẩn" : "Hiện"}</button></div></div>
          <button className="btn-primary mt-2 w-full" disabled={loading}>{loading ? "Đang đăng nhập..." : <>Đăng nhập <UiIcon name="arrow-right" size={18}/></>}</button>
        </form>
        <p className="mt-8 text-center text-sm text-muted">Chưa có tài khoản? <Link className="font-bold text-primary hover:underline" href="/register">Đăng ký ngay</Link></p>
      </div>
    </section>
  );
}
