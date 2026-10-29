"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { api } from "@/lib/api";
import type { DocumentItem, QuizHistory } from "@/lib/types";

export function SiteShell({children}:{children:React.ReactNode}) {
  const path=usePathname(); const router=useRouter();
  const {token,user,signOut,initializing}=useAuth();
  const [isDark,setIsDark]=useState(false);
  const [mobile,setMobile]=useState(false);
  const [search,setSearch]=useState("");
  const [searchOpen,setSearchOpen]=useState(false);
  const [docs,setDocs]=useState<DocumentItem[]>([]);
  const [alerts,setAlerts]=useState<QuizHistory[]>([]);
  const [alertsOpen,setAlertsOpen]=useState(false);
  const searchBox=useRef<HTMLDivElement>(null);

  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    let chosen: "light" | "dark" | "system" = "system";
    try {
      const saved = window.localStorage.getItem("edumind-theme");
      if (saved === "light" || saved === "dark" || saved === "system") chosen = saved;
    } catch { /* Theme works with disabled browser storage. */ }
    const sync = () => {
      let selected = chosen;
      try {
        const stored = window.localStorage.getItem("edumind-theme");
        if (stored === "light" || stored === "dark" || stored === "system") selected = stored;
      } catch { /* ignore */ }
      const isDark = selected === "dark" || (selected === "system" && query.matches);
      document.documentElement.classList.toggle("dark", isDark);
      document.documentElement.style.colorScheme = isDark ? "dark" : "light";
      setIsDark(isDark);
    };
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);
  function toggleTheme() {
    const next = isDark ? "light" : "dark";
    try { window.localStorage.setItem("edumind-theme", next); } catch { /* storage disabled */ }
    const dark = next === "dark";
    document.documentElement.classList.toggle("dark", dark);
    document.documentElement.style.colorScheme = dark ? "dark" : "light";
    setIsDark(dark);
  }
  // Close search results only when focus or click moves outside the search surface.
  useEffect(() => {
    if (!searchOpen) return;
    const outside = (event: PointerEvent) => {
      if (!searchBox.current?.contains(event.target as Node)) setSearchOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [searchOpen]);
  useEffect(()=>{
    if(!token){setDocs([]);setAlerts([]);return;}
    let active=true;
    void api.listDocuments(token).then(items=>{if(active)setDocs(items);}).catch(()=>{});
    return ()=>{active=false;};
  },[token,path]);
  const hits=useMemo(()=>docs.filter(d=>d.original_filename.toLocaleLowerCase("vi").includes(search.trim().toLocaleLowerCase("vi"))).slice(0,5),[search,docs]);
  function searchSubmit(e:FormEvent){e.preventDefault();setSearchOpen(false);if(search.trim()){router.push(`/documents?search=${encodeURIComponent(search.trim())}`);setSearch("");}}
  function logout(){setMobile(false);signOut();router.replace("/login");}
  async function toggleAlerts(){
    if(alertsOpen){setAlertsOpen(false);return;}
    setAlertsOpen(true);
    if(token)try{setAlerts((await api.quizHistory(token)).filter(q=>q.status==="submitted").sort((a,b)=>(b.submitted_at||"").localeCompare(a.submitted_at||"")).slice(0,5));}catch{setAlerts([]);}
  }
  const navItem=(href:string,label:string,icon:"chart"|"book"|"home")=><Link href={href} onClick={()=>setMobile(false)} className={`${(href === "/" ? path === "/" : path.startsWith(href))?"nav-pill-active":"nav-pill"} flex items-center gap-2`}><UiIcon name={icon} size={17}/>{label}</Link>;
  return <div className="relative min-h-screen overflow-x-clip bg-bg font-sans text-fg">
    <a href="#main-content" className="edm-skip-link">Bỏ qua điều hướng</a>
    <header className="sticky top-0 z-50 border-b border-line/80 bg-surface/95 backdrop-blur-xl">
      <div className="mx-auto flex min-h-[76px] w-full max-w-[1510px] items-center gap-3 px-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label="EduMind AI – Trang chủ"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-700 text-white shadow-md shadow-violet-500/20"><UiIcon name="brain" size={22}/></span><span className="whitespace-nowrap text-lg font-bold tracking-tight text-fg dark:text-white">EduMind <span className="text-violet-600 dark:text-violet-400">AI</span></span></Link>
        <nav className="ml-4 hidden items-center gap-1 lg:flex" aria-label="Điều hướng">{token?<>{navItem("/","Trang chủ","home")}{navItem("/dashboard","Tổng quan","chart")}{navItem("/documents","Tài liệu","book")}{user?.role === "admin" && navItem("/admin","Quản trị","chart")}</>:null}</nav>
        {token&&<div ref={searchBox} className="relative ml-auto hidden min-w-0 max-w-sm flex-1 items-center lg:flex">
          <form className="edm-search-shell group flex w-full items-center gap-2" role="search" onSubmit={searchSubmit} onKeyDown={e=>{if(e.key==="Escape")setSearchOpen(false);}}><UiIcon name="search" size={17} className="shrink-0 text-muted"/><input autoComplete="off" aria-label="Tìm trong thư viện PDF" aria-expanded={searchOpen && !!search.trim()} aria-controls="edm-search-results" placeholder="Tìm tài liệu nhanh..." value={search} onFocus={()=>setSearchOpen(true)} onChange={e=>{setSearch(e.target.value);setSearchOpen(true);}} className="edm-search-field w-full min-w-0 flex-1 bg-transparent text-sm text-fg placeholder:text-muted"/><kbd aria-hidden="true" className="rounded-lg border border-line px-2 py-1 text-[10px] text-muted">Enter</kbd></form>
          {searchOpen&&search.trim()&&<div id="edm-search-results" role="region" aria-label="Kết quả tìm tài liệu" className="absolute inset-x-0 top-full z-50 mt-2 overflow-hidden rounded-2xl border border-line bg-surface p-2 shadow-panel">{hits.length?hits.map(d=><button key={d.id} type="button" onMouseDown={e=>e.preventDefault()} onClick={()=>{setSearch("");setSearchOpen(false);router.push(`/documents/${encodeURIComponent(d.id)}`);}} className="flex w-full items-center gap-2 truncate rounded-xl px-3 py-2.5 text-left text-xs hover:bg-violet-50 dark:hover:bg-slate-800"><UiIcon name="file" size={15}/><span className="truncate">{d.original_filename}</span></button>):<p className="px-3 py-3 text-xs text-muted">Chưa tìm thấy tài liệu phù hợp.</p>}</div>}
        </div>}
        <div className={`${token?"":"ml-auto"} flex shrink-0 items-center gap-1.5 sm:gap-2`}>
          <button type="button" onClick={toggleTheme}
            className="edm-theme-toggle" aria-label={isDark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
            title={isDark ? "Chuyển sang sáng" : "Chuyển sang tối"} aria-pressed={isDark}>
            <UiIcon name={isDark ? "sun" : "moon-star"} size={21}/>
          </button>
          {token&&<div className="relative"><button type="button" className="header-icon-btn" onClick={()=>void toggleAlerts()} aria-label="Thông báo kết quả học tập" aria-expanded={alertsOpen}><UiIcon name="bell" size={19}/></button>{alertsOpen&&<div className="absolute right-0 top-full mt-3 w-[min(340px,90vw)] rounded-2xl border border-line bg-surface p-4 shadow-xl dark:border-slate-700 dark:bg-slate-900"><h3 className="text-sm font-bold">Hoạt động học tập</h3><p className="mt-1 text-xs text-muted">Những bài Quiz đã nộp gần đây</p>{alerts.length?alerts.map(q=><Link href={`/documents/${encodeURIComponent(q.document_id)}`} key={q.id} onClick={()=>setAlertsOpen(false)} className="mt-2 block rounded-xl bg-surface-2 p-3 text-xs hover:bg-violet-50 dark:bg-slate-800"><p className="font-semibold">Đã hoàn thành Quiz</p><p className="mt-1 text-muted">{q.correct_count ?? "—"}/{q.total_questions} câu đúng</p></Link>):<p className="mt-4 rounded-xl bg-surface-2 p-3 text-xs text-muted dark:bg-slate-800">Chưa có hoạt động mới.</p>}</div>}</div>}
          {token?<div className="group relative hidden items-center gap-2 rounded-full border border-line p-1 pr-3 sm:flex dark:border-slate-700"><span className="grid h-8 w-8 place-items-center rounded-full bg-violet-100 font-semibold text-primary dark:bg-violet-500/20 dark:text-violet-300">{user?.full_name?.trim().charAt(0).toUpperCase()||"U"}</span><span className="max-w-28 truncate text-xs font-semibold">{user?.full_name||"Tài khoản"}</span><button type="button" onClick={logout} className="rounded-full p-1 text-muted hover:text-rose-500" title="Đăng xuất" aria-label="Đăng xuất"><UiIcon name="logout" size={16}/></button></div>:<div className="hidden items-center gap-2 sm:flex"><Link className="nav-pill" href="/login">Đăng nhập</Link><Link className="btn-primary text-xs" href="/register">Bắt đầu</Link></div>}
          <button className="header-icon-btn lg:hidden" type="button" aria-label="Mở menu" aria-expanded={mobile} onClick={()=>setMobile(v=>!v)}><UiIcon name={mobile?"x":"menu"} size={22}/></button>
        </div>
      </div>
      {mobile&&<div className="space-y-3 border-t border-line bg-surface px-4 py-4 lg:hidden"><nav aria-label="Điều hướng di động" className="flex flex-col gap-1">{token?<>{navItem("/","Trang chủ","home")}{navItem("/dashboard","Tổng quan","chart")}{navItem("/documents","Tài liệu","book")}{user?.role === "admin" && navItem("/admin","Quản trị","chart")}<button className="btn-secondary justify-start" onClick={logout}>Đăng xuất</button></>:<><Link className="nav-pill" href="/login">Đăng nhập</Link><Link className="btn-primary" href="/register">Tạo tài khoản</Link></>}</nav>{token&&<form onSubmit={searchSubmit} className="flex gap-2"><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Tìm tài liệu..." className="input-field"/><button className="btn-primary" type="submit" aria-label="Tìm kiếm"><UiIcon name="search" size={18}/></button></form>}</div>}
    </header>
    <main id="main-content" className="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8 lg:py-9">{children}</main>
    <footer className="mt-12 border-t border-line/70 py-5 text-center text-xs text-muted dark:border-slate-800">EduMind AI · Không gian học tập cá nhân</footer>
  </div>;
}
