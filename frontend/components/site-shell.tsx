"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";

export function SiteShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { token, user, signOut } = useAuth();
  const documentsActive = pathname.startsWith("/documents");

  const handleLogout = () => {
    signOut();
    router.replace("/login");
  };

  return (
    <div className="min-h-screen bg-canvas">
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/" className="flex items-center gap-3" aria-label="EduMind AI - Trang chủ">
            <span className="grid h-10 w-10 place-items-center rounded-2xl bg-navy text-lg font-bold text-white">E</span>
            <span className="text-lg font-extrabold tracking-tight text-navy">EduMind <span className="text-mint">AI</span></span>
          </Link>
          <nav className="flex items-center gap-2 sm:gap-3" aria-label="Điều hướng chính">
            {token ? (
              <>
                <Link className={documentsActive ? "nav-pill-active" : "nav-pill"} href="/documents">Tài liệu</Link>
                <span className="hidden max-w-44 truncate text-sm text-slate-600 sm:block" title={user?.email}>{user?.full_name}</span>
                <button onClick={handleLogout} className="btn-quiet" type="button">Đăng xuất</button>
              </>
            ) : (
              <>
                <Link href="/login" className="nav-pill">Đăng nhập</Link>
                <Link href="/register" className="btn-primary text-sm">Đăng ký</Link>
              </>
            )}
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 sm:py-10">{children}</main>
      <footer className="mx-auto max-w-6xl px-4 pb-8 text-center text-xs text-slate-500 sm:px-6">
        EduMind AI · Bước 6 · Frontend thử nghiệm, dữ liệu lấy từ FastAPI
      </footer>
    </div>
  );
}
