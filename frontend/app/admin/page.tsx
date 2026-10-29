"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AuthGuard } from "@/components/auth-guard";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";

function AdminOverview() {
  const { token, user, signOut } = useAuth();
  const [report, setReport] = useState<{ users: number; documents: number } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const refresh = useCallback(async () => {
    if (!token || user?.role !== "admin") return;
    setBusy(true); setError("");
    try { setReport(await api.adminOverview(token)); }
    catch (err) {
      if (err instanceof ApiError && err.status === 401) signOut();
      else setError(err instanceof ApiError && err.status === 403 ? "Tài khoản không có quyền quản trị." : err instanceof Error ? err.message : "Không lấy được thống kê quản trị.");
    } finally { setBusy(false); }
  }, [token, user, signOut]);
  useEffect(() => { void refresh(); }, [refresh]);
  if (user?.role !== "admin") return <section className="panel"><h1 className="text-xl font-bold">Không có quyền truy cập</h1><p className="mt-2 text-sm text-slate-600">Chỉ quản trị viên mới sử dụng được chức năng này.</p><Link href="/dashboard" className="mt-4 inline-block font-semibold text-violet-700">Về tổng quan học tập</Link></section>;
  return <section className="panel space-y-6">
    <div className="flex flex-wrap justify-between gap-3"><div><p className="section-eyebrow">Quản trị hệ thống</p><h1 className="section-title mt-2">Tổng quan EduMind AI</h1><p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Thống kê thật từ API /admin/overview. Quyền truy cập được Backend kiểm tra lại.</p></div><button type="button" onClick={() => void refresh()} disabled={busy} className="btn-secondary">{busy ? "Đang đọc dữ liệu..." : "Làm mới"}</button></div>
    {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-300">{error}</p>}
    <div className="grid gap-4 sm:grid-cols-2"><div className="rounded-2xl border border-slate-200 p-5 dark:border-slate-700"><p className="text-sm text-slate-500">Tài khoản</p><p className="mt-1 text-3xl font-bold">{report?.users ?? "—"}</p></div><div className="rounded-2xl border border-slate-200 p-5 dark:border-slate-700"><p className="text-sm text-slate-500">Tài liệu đã tạo</p><p className="mt-1 text-3xl font-bold">{report?.documents ?? "—"}</p></div></div>
    <p className="text-sm leading-7 text-slate-600 dark:text-slate-300">Quản lý lớp học và duyệt KnowledgeUnit chưa triển khai vì Backend hiện chưa có mô hình lớp, quyền giáo viên, endpoint kiểm duyệt và nhật ký phê duyệt. Trang này không giả lập những chức năng đó.</p>
  </section>;
}

export default function AdminPage() { return <AuthGuard><AdminOverview/></AuthGuard>; }
