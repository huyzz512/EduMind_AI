"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";

export default function RegisterPage() {
  const router = useRouter();
  const { token, signIn } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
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
    <section className="mx-auto max-w-lg space-y-6">
      <div className="text-center">
        <p className="mb-2 font-semibold text-teal-700">Bắt đầu với EduMind</p>
        <h1 className="text-3xl font-extrabold text-navy">Tạo tài khoản mới</h1>
      </div>
      <div className="panel">
        <form onSubmit={submit} className="space-y-5">
          <ErrorMessage message={error}/>
          <div><label className="input-label" htmlFor="full-name">Họ và tên</label>
            <input className="input-field" id="full-name" minLength={2} maxLength={150} required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Nguyễn Văn A" autoComplete="name" /></div>
          <div><label className="input-label" htmlFor="register-email">Email</label>
            <input className="input-field" id="register-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="example@gmail.com" autoComplete="email"/></div>
          <div><label className="input-label" htmlFor="register-password">Mật khẩu (8–128 ký tự)</label>
            <input className="input-field" id="register-password" type="password" minLength={8} maxLength={128} required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></div>
          <div><label className="input-label" htmlFor="confirm-password">Nhập lại mật khẩu</label>
            <input className="input-field" id="confirm-password" type="password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" /></div>
          <button className="btn-primary w-full" disabled={loading}>{loading ? "Đang tạo tài khoản..." : "Đăng ký & đăng nhập →"}</button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-600">Đã có tài khoản? <Link href="/login" className="font-bold text-teal-700 hover:underline">Đăng nhập</Link></p>
      </div>
    </section>
  );
}
