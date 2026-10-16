"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage } from "@/components/error-message";

export default function LoginPage() {
  const router = useRouter();
  const { token, signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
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
    <section className="mx-auto max-w-lg space-y-6">
      <div className="text-center">
        <p className="mb-2 font-semibold text-teal-700">Chào mừng trở lại</p>
        <h1 className="text-3xl font-extrabold text-navy">Đăng nhập EduMind AI</h1>
        <p className="mt-2 text-sm text-slate-600">Sử dụng tài khoản đã tạo ở Backend Bước 4.</p>
      </div>
      <div className="panel">
        <form onSubmit={handleSubmit} className="space-y-5">
          <ErrorMessage message={error} />
          <div><label htmlFor="email" className="input-label">Email</label>
            <input id="email" className="input-field" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="example@gmail.com" /></div>
          <div><label htmlFor="password" className="input-label">Mật khẩu</label>
            <input id="password" className="input-field" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Nhập mật khẩu" /></div>
          <button className="btn-primary w-full" disabled={loading}>{loading ? "Đang đăng nhập..." : "Đăng nhập →"}</button>
        </form>
        <p className="mt-6 text-center text-sm text-slate-600">Chưa có tài khoản? <Link className="font-bold text-teal-700 hover:underline" href="/register">Đăng ký</Link></p>
      </div>
      <p className="text-center text-xs text-slate-500">Phiên demo lưu token trong RAM: tải lại trang sẽ cần đăng nhập lại.</p>
    </section>
  );
}
