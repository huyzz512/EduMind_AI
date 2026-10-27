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
  const [theme,setTheme]=useState<"light"|"dark">("light");
  const [mobile,setMobile]=useState(false);
  const [search,setSearch]=useState("");
  const [searchOpen,setSearchOpen]=useState(false);
  const [docs,setDocs]=useState<DocumentItem[]>([]);
  const [alerts,setAlerts]=useState<QuizHistory[]>([]);
  const [alertsOpen,setAlertsOpen]=useState(false);
  const searchBox=useRef<HTMLDivElement>(null);

  useEffect(()=>{
    const saved=localStorage.getItem("edumind-theme");
    const next=saved==="dark"||saved==="light"?saved:(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");
    setTheme(next);document.documentElement.classList.toggle("dark",next==="dark");
  },[]);
  useEffect(()=>{
    if(!token){setDocs([]);setAlerts([]);return;}
    let active=true;
    void api.listDocuments(token).then(items=>{if(active)setDocs(items);}).catch(()=>{});
    return ()=>{active=false;};
  },[token,path]);
  const hits=useMemo(()=>docs.filter(d=>d.original_filename.toLocaleLowerCase("vi").includes(search.trim().toLocaleLowerCase("vi"))).slice(0,5),[search,docs]);
  function toggleTheme(){const next=theme==="light"?"dark":"light";setTheme(next);document.documentElement.classList.toggle("dark",next==="dark");localStorage.setItem("edumind-theme",next);}
  function searchSubmit(e:FormEvent){e.preventDefault();setSearchOpen(false);if(search.trim()){router.push(`/documents?search=${encodeURIComponent(search.trim())}`);setSearch("");}}
  function logout(){setMobile(false);signOut();router.replace("/login");}
  async function toggleAlerts(){
    if(alertsOpen){setAlertsOpen(false);return;}
    setAlertsOpen(true);
    if(token)try{setAlerts((await api.quizHistory(token)).filter(q=>q.status==="submitted").sort((a,b)=>(b.submitted_at||"").localeCompare(a.submitted_at||"")).slice(0,5));}catch{setAlerts([]);}
  }
  const navItem=(href:string,label:string,icon:"chart"|"book"|"home")=><Link href={href} onClick={()=>setMobile(false)} className={`${(href === "/" ? path === "/" : path.startsWith(href))?"nav-pill-active":"nav-pill"} flex items-center gap-2`}><UiIcon name={icon} size={17}/>{label}</Link>;
  return <div className="relative min-h-screen bg-slate-50 font-sans text-slate-800 transition-colors dark:bg-slate-950 dark:text-slate-100">
    <header className="sticky top-0 z-50 border-b border-slate-200/80 bg-white/90 backdrop-blur-xl dark:border-slate-800 dark:bg-slate-900/90">
      <div className="mx-auto flex min-h-[76px] w-full max-w-[1510px] items-center gap-3 px-4 sm:px-6 lg:px-8">
        <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label="EduMind AI – Trang chủ"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-700 text-white shadow-md shadow-violet-500/20"><UiIcon name="brain" size={22}/></span><span className="whitespace-nowrap text-lg font-bold tracking-tight text-slate-900 dark:text-white">EduMind <span className="text-violet-600 dark:text-violet-400">AI</span></span></Link>
        <nav className="ml-4 hidden items-center gap-1 lg:flex" aria-label="Điều hướng">{token?<>{navItem("/","Trang chủ","home")}{navItem("/dashboard","Tổng quan","chart")}{navItem("/documents","Tài liệu","book")}{user?.role === "admin" && navItem("/admin","Quản trị","chart")}</>:null}</nav>
        {token&&<div ref={searchBox} className="relative ml-auto hidden min-w-0 max-w-sm flex-1 items-center lg:flex">
          <form className="flex w-full items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 transition-colors focus-within:border-violet-400 dark:border-slate-700 dark:bg-slate-800" onSubmit={searchSubmit}><UiIcon name="search" size={17} className="shrink-0 text-slate-400"/><input aria-label="Tìm trong thư viện PDF" placeholder="Tìm tài liệu nhanh..." value={search} onFocus={()=>setSearchOpen(true)} onBlur={()=>window.setTimeout(()=>setSearchOpen(false),150)} onChange={e=>{setSearch(e.target.value);setSearchOpen(true);}} className="w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-slate-400"/><kbd className="rounded border border-slate-200 px-1.5 py-0.5 text-[10px] text-slate-400 dark:border-slate-700">↵</kbd></form>
          {searchOpen&&search.trim()&&<div className="absolute inset-x-0 top-full mt-2 overflow-hidden rounded-2xl border border-slate-200 bg-white p-2 shadow-xl dark:border-slate-700 dark:bg-slate-900">{hits.length?hits.map(d=><button key={d.id} type="button" onMouseDown={e=>e.preventDefault()} onClick={()=>{setSearch("");setSearchOpen(false);router.push(`/documents/${encodeURIComponent(d.id)}`);}} className="flex w-full items-center gap-2 truncate rounded-xl px-3 py-2.5 text-left text-xs hover:bg-violet-50 dark:hover:bg-slate-800"><UiIcon name="file" size={15}/><span className="truncate">{d.original_filename}</span></button>):<p className="px-3 py-3 text-xs text-slate-500">Chưa tìm thấy tài liệu phù hợp.</p>}</div>}
        </div>}
        <div className={`${token?"":"ml-auto"} flex shrink-0 items-center gap-1.5 sm:gap-2`}>
          <button className="header-icon-btn" type="button" onClick={toggleTheme} title={theme==="dark"?"Chế độ sáng":"Chế độ tối"} aria-label="Chuyển giao diện sáng tối"><UiIcon name={theme==="dark"?"sun":"moon"} size={19}/></button>
          {token&&<div className="relative"><button type="button" className="header-icon-btn" onClick={()=>void toggleAlerts()} aria-label="Thông báo kết quả học tập" aria-expanded={alertsOpen}><UiIcon name="bell" size={19}/></button>{alertsOpen&&<div className="absolute right-0 top-full mt-3 w-[min(340px,90vw)] rounded-2xl border border-slate-200 bg-white p-4 shadow-xl dark:border-slate-700 dark:bg-slate-900"><h3 className="text-sm font-bold">Hoạt động học tập</h3><p className="mt-1 text-xs text-slate-400">Những bài Quiz đã nộp gần đây</p>{alerts.length?alerts.map(q=><Link href={`/documents/${encodeURIComponent(q.document_id)}`} key={q.id} onClick={()=>setAlertsOpen(false)} className="mt-2 block rounded-xl bg-slate-50 p-3 text-xs hover:bg-violet-50 dark:bg-slate-800"><p className="font-semibold">Đã hoàn thành Quiz</p><p className="mt-1 text-slate-500">{q.correct_count ?? "—"}/{q.total_questions} câu đúng</p></Link>):<p className="mt-4 rounded-xl bg-slate-50 p-3 text-xs text-slate-500 dark:bg-slate-800">Chưa có hoạt động mới.</p>}</div>}</div>}
          {token?<div className="group relative hidden items-center gap-2 rounded-full border border-slate-200 p-1 pr-3 sm:flex dark:border-slate-700"><span className="grid h-8 w-8 place-items-center rounded-full bg-violet-100 font-semibold text-violet-700 dark:bg-violet-500/20 dark:text-violet-300">{user?.full_name?.trim().charAt(0).toUpperCase()||"U"}</span><span className="max-w-28 truncate text-xs font-semibold">{user?.full_name||"Tài khoản"}</span><button type="button" onClick={logout} className="rounded-full p-1 text-slate-400 hover:text-rose-500" title="Đăng xuất" aria-label="Đăng xuất"><UiIcon name="logout" size={16}/></button></div>:<div className="hidden items-center gap-2 sm:flex"><Link className="nav-pill" href="/login">Đăng nhập</Link><Link className="btn-primary text-xs" href="/register">Bắt đầu</Link></div>}
          <button className="header-icon-btn lg:hidden" type="button" aria-label="Mở menu" aria-expanded={mobile} onClick={()=>setMobile(v=>!v)}><UiIcon name={mobile?"x":"menu"} size={22}/></button>
        </div>
      </div>
      {mobile&&<div className="space-y-2 border-t border-slate-100 p-4 lg:hidden dark:border-slate-800"><nav className="flex flex-col gap-1">{token?<>{navItem("/","Trang chủ","home")}{navItem("/dashboard","Tổng quan","chart")}{navItem("/documents","Tài liệu","book")}{user?.role === "admin" && navItem("/admin","Quản trị","chart")}<button className="btn-secondary justify-start" onClick={logout}>Đăng xuất</button></>:<><Link className="nav-pill" href="/login">Đăng nhập</Link><Link className="btn-primary" href="/register">Tạo tài khoản</Link></>}</nav>{token&&<form onSubmit={searchSubmit} className="flex gap-2"><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Tìm tài liệu..." className="input-field"/><button className="btn-primary" type="submit" aria-label="Tìm kiếm"><UiIcon name="search" size={18}/></button></form>}</div>}
    </header>
    <main className="mx-auto w-full max-w-[1510px] px-4 py-7 sm:px-6 lg:px-8 lg:py-9">{children}</main>
    <footer className="mt-12 border-t border-slate-200/70 py-5 text-center text-xs text-slate-400 dark:border-slate-800">EduMind AI · Không gian học tập cá nhân</footer>
  </div>;
}
