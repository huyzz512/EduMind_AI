"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";
import { UiIcon } from "@/components/ui-icon";

export default function RegisterPage() {
  const router = useRouter();
  const { token, signIn } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { if (token) router.replace("/documents"); }, [router, token]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (password !== confirm) { setError("Xác nhận mật khẩu không khớp."); return; }
    setLoading(true);
    try {
      await api.register({ email: email.trim(), full_name: fullName.trim(), password });
      // Tao xong tai khoan thi dang nhap luon, chi gui password den FastAPI.
      await signIn(email.trim(), password);
      router.replace("/documents");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể đăng ký.");
    } finally { setLoading(false); }
  }

  return (
    <section className="edm-auth-layout mx-auto grid max-w-5xl overflow-hidden rounded-[24px] border border-line bg-surface shadow-panel lg:grid-cols-2">
      <div className="relative hidden min-h-[640px] flex-col justify-between overflow-hidden edm-auth-aside p-10 text-white lg:flex">
        <div aria-hidden className="pointer-events-none absolute -right-32 top-20 h-96 w-96 rounded-full border border-white/10 bg-surface/[.06]"/>
        <span className="relative inline-flex items-center gap-2 text-sm font-bold text-violet-100"><UiIcon name="sparkles" size={18}/> BẮT ĐẦU HÀNH TRÌNH</span>
        <div className="relative space-y-5"><span className="grid h-16 w-16 place-items-center rounded-[20px] border border-white/20 bg-surface/10"><UiIcon name="graduation" size={35}/></span><h2 className="text-4xl font-bold leading-tight tracking-tight">Kiến thức của bạn.<br/>Tương lai của bạn.</h2><p className="max-w-xs leading-8 text-violet-50/85">Lưu tài liệu, tạo học liệu và luyện tập mọi lúc với không gian học tập riêng tư.</p></div>
        <p className="relative text-xs text-violet-100/70">EduMind AI · Học tập từ tài liệu của bạn</p>
      </div>
      <div className="flex flex-col justify-center px-6 py-12 sm:px-12 lg:py-14">
        <div className="mb-7"><p className="section-eyebrow">Tham gia EduMind</p><h1 className="mt-3 text-3xl font-bold text-fg sm:text-4xl">Tạo tài khoản</h1><p className="mt-3 text-sm text-muted">Chỉ vài thao tác để xây dựng không gian học tập của bạn.</p></div>
        <form onSubmit={submit} className="space-y-4">
          <ErrorMessage message={error}/>
          <div><label className="input-label" htmlFor="full-name">Họ và tên</label><input className="input-field" id="full-name" minLength={2} maxLength={150} required value={fullName} onChange={e=>setFullName(e.target.value)} placeholder="Nguyễn Văn A" autoComplete="name" /></div>
          <div><label className="input-label" htmlFor="register-email">Địa chỉ email</label><input className="input-field" id="register-email" type="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="tenban@example.com" autoComplete="email"/></div>
          <div><label className="input-label" htmlFor="register-password">Mật khẩu <span className="font-normal text-muted">(8–128 ký tự)</span></label><div className="edm-field-shell relative"><input className="input-field pr-20" id="register-password" type={showPassword ? "text" : "password"} minLength={8} maxLength={128} required value={password} onChange={e=>setPassword(e.target.value)} autoComplete="new-password" placeholder="Tạo mật khẩu"/><button type="button" aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"} aria-pressed={showPassword} onClick={() => setShowPassword(v => !v)} className="absolute inset-y-1 right-2 min-w-14 rounded-lg px-2 text-xs font-semibold text-primary hover:bg-primary-soft">{showPassword ? "Ẩn" : "Hiện"}</button></div></div>
          <div><label className="input-label" htmlFor="confirm-password">Xác nhận mật khẩu</label><div className="edm-field-shell relative"><input className="input-field pr-20" id="confirm-password" type={showConfirm ? "text" : "password"} required value={confirm} onChange={e=>setConfirm(e.target.value)} autoComplete="new-password" placeholder="Nhập lại mật khẩu"/><button type="button" aria-label={showConfirm ? "Ẩn mật khẩu xác nhận" : "Hiện mật khẩu xác nhận"} aria-pressed={showConfirm} onClick={() => setShowConfirm(v => !v)} className="absolute inset-y-1 right-2 min-w-14 rounded-lg px-2 text-xs font-semibold text-primary hover:bg-primary-soft">{showConfirm ? "Ẩn" : "Hiện"}</button></div></div>
          <button className="btn-primary mt-3 w-full" disabled={loading}>{loading ? "Đang tạo tài khoản..." : <>Tạo tài khoản <UiIcon name="arrow-right" size={18}/></>}</button>
        </form>
        <p className="mt-7 text-center text-sm text-muted">Đã có tài khoản? <Link href="/login" className="font-bold text-primary hover:underline">Đăng nhập</Link></p>
      </div>
    </section>
  );
}
