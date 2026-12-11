"use client";
import { MotionNav } from "@/components/motion-nav";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth-provider";
import { UiIcon } from "@/components/ui-icon";
import { api } from "@/lib/api";
import type { DocumentItem, QuizHistory } from "@/lib/types";
import { useDismissibleLayer } from "@/lib/use-dismissible-layer";
import dynamic from "next/dynamic";
import { StudyProvider, useStudy } from "@/components/study-provider";
import { Pomodoro } from "@/components/pomodoro";

const EvidenceDrawer = dynamic(() => import("@/components/evidence-drawer").then(module => module.EvidenceDrawer), { ssr: false });
const CommandPalette = dynamic(() => import("@/components/command-palette").then(module => module.CommandPalette), { ssr: false });

export function SiteShell({children}:{children:React.ReactNode}) {
  return <StudyProvider><ShellContent>{children}</ShellContent></StudyProvider>;
}

function ShellContent({children}:{children:React.ReactNode}) {
  const path=usePathname(); const router=useRouter();
  const {token,user,signOut,initializing}=useAuth();
  const { focusMode, setFocusMode, evidence, paletteOpen, setPaletteOpen, preferences, setPreference } = useStudy();
  const [displayOpen, setDisplayOpen] = useState(false);
  const [paletteInitialMode, setPaletteInitialMode] = useState<"commands" | "documents">("commands");
  useEffect(() => { if (!paletteOpen) setPaletteInitialMode("commands"); }, [paletteOpen]);
  const displayBox = useRef<HTMLDivElement>(null);
  const displayButton = useRef<HTMLButtonElement>(null);
  useDismissibleLayer(displayOpen, () => setDisplayOpen(false), displayBox, displayButton);
  const themeBusy = useRef(false);
  const [isDark,setIsDark]=useState(false);
  const [mobile,setMobile]=useState(false);
  const [search,setSearch]=useState("");
  const [searchOpen,setSearchOpen]=useState(false);
  const [docs,setDocs]=useState<DocumentItem[]>([]);
  const [alerts,setAlerts]=useState<QuizHistory[]>([]);
  const [alertsOpen,setAlertsOpen]=useState(false);
  const [alertsLoading,setAlertsLoading]=useState(false);
  const [alertsError,setAlertsError]=useState(false);
  const searchBox=useRef<HTMLDivElement>(null);
  const alertsBox=useRef<HTMLDivElement>(null);
  const alertsButton=useRef<HTMLButtonElement>(null);
  const mobilePanel=useRef<HTMLDivElement>(null);
  const mobileButton=useRef<HTMLButtonElement>(null);
  const alertsRequest=useRef(0);
  useDismissibleLayer(searchOpen,()=>setSearchOpen(false),searchBox);
  useDismissibleLayer(alertsOpen,()=>setAlertsOpen(false),alertsBox,alertsButton);
  useDismissibleLayer(mobile,()=>setMobile(false),mobilePanel,mobileButton);
  useEffect(()=>{setMobile(false);setSearchOpen(false);setAlertsOpen(false);},[path]);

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
  function toggleTheme(origin?: { clientX: number; clientY: number }) {
    if (themeBusy.current) return;
    const next = isDark ? "light" : "dark";
    const apply = () => {
      try { window.localStorage.setItem("edumind-theme", next); } catch { /* storage disabled */ }
      document.documentElement.classList.toggle("dark", next === "dark");
      document.documentElement.style.colorScheme = next;
      setIsDark(next === "dark");
    };
    const transitionDocument = document as Document & { startViewTransition?: (callback: () => void) => { ready: Promise<void>; finished: Promise<void> } };
    if (!transitionDocument.startViewTransition || preferences.lowBandwidth || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { apply(); return; }
    const button = document.querySelector(".edm-theme-toggle")?.getBoundingClientRect();
    const x = origin?.clientX || (button ? button.left + button.width / 2 : innerWidth / 2);
    const y = origin?.clientY || (button ? button.top + button.height / 2 : 32);
    const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    themeBusy.current = true;
    const transition = transitionDocument.startViewTransition(apply);
    void transition.ready.then(() => {
      document.documentElement.animate({ clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
        { duration: 300, easing: "cubic-bezier(0.22, 1, 0.36, 1)", pseudoElement: "::view-transition-new(root)" });
    }).catch(() => { /* The browser can skip a transition; the theme is already applied. */ });
    void transition.finished.catch(() => {}).finally(() => { themeBusy.current = false; });
  }
  useEffect(() => {
    const command = () => toggleTheme();
    window.addEventListener("edumind:toggle-theme", command);
    return () => window.removeEventListener("edumind:toggle-theme", command);
  });
  useEffect(()=>{
    alertsRequest.current++;setAlerts([]);setAlertsLoading(false);setAlertsOpen(false);setAlertsError(false);
  },[token]);
  useEffect(()=>{
    if(!token){setDocs([]);setAlerts([]);return;}
    const controller = new AbortController();
    void api.listDocuments(token, controller.signal).then(items=>{if(!controller.signal.aborted)setDocs(items);}).catch(()=>{});
    return ()=>controller.abort();
  },[token,path]);
  const hits=useMemo(()=>docs.filter(d=>d.original_filename.toLocaleLowerCase("vi").includes(search.trim().toLocaleLowerCase("vi"))).slice(0,5),[search,docs]);
  function searchSubmit(e:FormEvent){e.preventDefault();setSearchOpen(false);if(search.trim()){router.push(`/documents?search=${encodeURIComponent(search.trim())}`);setSearch("");}}
  function logout(){setMobile(false);signOut();router.replace("/login");}
  async function toggleAlerts(){
    if(alertsOpen){setAlertsOpen(false);return;}
    const request=++alertsRequest.current;
    setAlertsOpen(true);setAlertsLoading(true);setAlertsError(false);
    try {
      const items=token ? await api.quizHistory(token) : [];
      if(request===alertsRequest.current)setAlerts(items.filter(q=>q.status==="submitted")
        .sort((a,b)=>(b.submitted_at||"").localeCompare(a.submitted_at||"")).slice(0,5));
    } catch {
      if(request===alertsRequest.current){setAlerts([]);setAlertsError(true);}
    } finally {if(request===alertsRequest.current)setAlertsLoading(false);}
  }
  const navItem=(href:string,label:string,icon:"chart"|"book"|"home")=>{
    const active=href==="/" ? path==="/" : path===href || path.startsWith(`${href}/`);
    return <Link href={href} onClick={()=>setMobile(false)} aria-current={active ? "page" : undefined}
      className={`${active?"nav-pill-active":"nav-pill"} flex items-center gap-2`}><UiIcon name={icon} size={17}/>{label}</Link>;
  };
  return <div className={`relative min-h-screen overflow-x-clip bg-bg font-sans text-fg ${focusMode ? "edm-focus-mode" : ""}`}>
    <a href="#main-content" className="edm-skip-link">Bỏ qua điều hướng</a>
    <header hidden={focusMode} className="edm-site-header sticky top-0 z-50 border-b border-line/80 bg-surface/95 backdrop-blur-xl">
      <div className="mx-auto flex min-h-[56px] w-full max-w-6xl items-center gap-2 px-4 sm:px-5">
        <Link href="/" className="flex shrink-0 items-center gap-2.5" aria-label="EduMind AI – Trang chủ"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-700 text-white shadow-md shadow-violet-500/20"><UiIcon name="brain" size={22}/></span><span className="whitespace-nowrap text-lg font-bold tracking-tight text-fg dark:text-white">EduMind <span className="text-violet-600 dark:text-violet-400">AI</span></span></Link>
        <MotionNav className="ml-1 hidden items-center gap-1 lg:flex" aria-label="Điều hướng">{token?<>{navItem("/","Trang chủ","home")}{navItem("/dashboard","Tổng quan","chart")}{navItem("/documents","Tài liệu","book")}{user?.role === "admin" && navItem("/admin","Quản trị","chart")}</>:null}</MotionNav>
        {token&&<div ref={searchBox} className="relative ml-auto hidden min-w-0 max-w-sm flex-1 items-center lg:flex">
          <form className="edm-search-shell group flex w-full items-center gap-2" role="search" onSubmit={searchSubmit} onKeyDown={e=>{if(e.key==="Escape")setSearchOpen(false);}}><UiIcon name="search" size={17} className="shrink-0 text-muted"/><input autoComplete="off" aria-label="Tìm trong thư viện PDF" aria-expanded={searchOpen && !!search.trim()} aria-controls="edm-search-results" placeholder="Tìm tài liệu nhanh..." value={search} onFocus={()=>setSearchOpen(true)} onClick={() => { setPaletteInitialMode("documents"); setPaletteOpen(true); }} onChange={e=>{setSearch(e.target.value);setSearchOpen(true);}} className="edm-search-field w-full min-w-0 flex-1 bg-transparent text-sm text-fg placeholder:text-muted"/><button type="submit" className="edm-search-submit" aria-label="Tìm tài liệu"><UiIcon name="search" size={15}/><span className="sr-only">Tìm</span></button></form>
          {searchOpen&&search.trim()&&<div id="edm-search-results" role="region" aria-label="Kết quả tìm tài liệu" className="edm-overlay-panel absolute inset-x-0 top-full z-50 mt-2 p-2">{hits.length?hits.map(d=><button key={d.id} type="button" onMouseDown={e=>e.preventDefault()} onClick={()=>{setSearch("");setSearchOpen(false);router.push(`/documents/${encodeURIComponent(d.id)}`);}} className="flex w-full items-center gap-2 truncate rounded-xl px-3 py-2.5 text-left text-xs hover:bg-primary-soft"><UiIcon name="file" size={15}/><span className="truncate">{d.original_filename}</span></button>):<p className="px-3 py-3 text-xs text-muted">Chưa tìm thấy tài liệu phù hợp.</p>}</div>}
        </div>}
        <div className={`${token?"ml-auto lg:ml-0":"ml-auto"} flex shrink-0 items-center gap-1.5 sm:gap-2`}>
          <div ref={displayBox} className="relative"><button ref={displayButton} type="button" className="header-icon-btn" aria-label="Trợ năng & Hiển thị" aria-expanded={displayOpen} onClick={() => setDisplayOpen(open => !open)}><span aria-hidden="true" className="text-sm font-bold">Aa</span></button>
            {displayOpen && <div className="edm-overlay-panel absolute right-0 top-full z-50 mt-3 w-[min(310px,86vw)] space-y-3 p-4" role="group" aria-label="Trợ năng & Hiển thị"><strong className="text-sm">Trợ năng & Hiển thị</strong>
              {([{ key: "dyslexia", title: "Hỗ trợ chứng khó đọc", note: "Giãn chữ, dòng 1.85; phông rõ nét" }, { key: "contrast", title: "Tương phản cao", note: "Viền và chữ rõ hơn" }, { key: "lowBandwidth", title: "Tiết kiệm dữ liệu", note: "Tắt chuyển động, giảm dữ liệu mỗi lượt" }] as const).map(option => <label key={option.key} className="flex min-h-11 cursor-pointer items-center justify-between gap-3 text-sm"><span>{option.title}<small className="block text-xs text-muted">{option.note}</small></span><input type="checkbox" checked={preferences[option.key]} onChange={event => setPreference(option.key, event.target.checked)}/></label>)}
            </div>}
          </div>
          {token && <button type="button" className="header-icon-btn" aria-label="Mở tìm kiếm nhanh (Ctrl hoặc Cmd K)" title="Tìm nhanh · Ctrl / ⌘ K" onClick={() => setPaletteOpen(true)}><UiIcon name="search" size={19}/></button>}
          <button type="button" onClick={event => toggleTheme(event.detail ? event : undefined)}
            className="edm-theme-toggle" aria-label={isDark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
            title={isDark ? "Chuyển sang sáng" : "Chuyển sang tối"} aria-pressed={isDark}>
            <UiIcon name={isDark ? "sun" : "moon-star"} size={21}/>
          </button>
          {token&&<div ref={alertsBox} className="relative"><button ref={alertsButton} type="button" className="header-icon-btn" onClick={()=>void toggleAlerts()} aria-label="Thông báo kết quả học tập" aria-expanded={alertsOpen} aria-controls={alertsOpen ? "learning-notifications" : undefined}><UiIcon name="bell" size={19}/></button>{alertsOpen&&<div id="learning-notifications" role="region" aria-label="Hoạt động học tập" className="edm-overlay-panel absolute right-0 top-full z-50 mt-3 w-[min(340px,90vw)] p-4"><h3 className="text-sm font-bold">Hoạt động học tập</h3><p className="mt-1 text-xs text-muted">Những bài Quiz đã nộp gần đây</p>{alertsLoading?<p role="status" className="mt-4 text-sm text-muted">Đang tải hoạt động...</p>:alertsError?<p role="alert" className="mt-4 text-sm text-danger">Không tải được hoạt động. Vui lòng thử lại.</p>:alerts.length?alerts.map(q=><Link href={`/documents/${encodeURIComponent(q.document_id)}`} key={q.id} onClick={()=>setAlertsOpen(false)} className="mt-2 block rounded-xl bg-surface-2 p-3 text-xs hover:bg-primary-soft"><p className="font-semibold">Đã hoàn thành Quiz</p><p className="mt-1 text-muted">{q.correct_count ?? "—"}/{q.total_questions} câu đúng</p></Link>):<p className="mt-4 rounded-xl bg-surface-2 p-3 text-xs text-muted dark:bg-slate-800">Chưa có hoạt động mới.</p>}</div>}</div>}
          {token?<div className="group relative hidden items-center gap-2 rounded-full border border-line p-1 pr-3 sm:flex dark:border-slate-700"><span className="grid h-8 w-8 place-items-center rounded-full bg-violet-100 font-semibold text-primary dark:bg-violet-500/20 dark:text-violet-300">{user?.full_name?.trim().charAt(0).toUpperCase()||"U"}</span><span className="max-w-28 truncate text-xs font-semibold">{user?.full_name||"Tài khoản"}</span><button type="button" onClick={logout} className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-muted transition-colors hover:bg-danger-soft hover:text-danger" title="Đăng xuất" aria-label="Đăng xuất"><UiIcon name="logout" size={16}/></button></div>:<div className="hidden items-center gap-2 sm:flex"><Link className="nav-pill" href="/login">Đăng nhập</Link><Link className="btn-primary text-xs" href="/register">Bắt đầu</Link></div>}
          <button ref={mobileButton} className="header-icon-btn lg:hidden" type="button" aria-label={mobile ? "Đóng menu" : "Mở menu"} aria-controls={mobile ? "mobile-navigation" : undefined} aria-expanded={mobile} onClick={()=>setMobile(v=>!v)}><UiIcon name={mobile?"x":"menu"} size={22}/></button>
        </div>
      </div>
      {token && <form role="search" aria-label="Tìm thư viện trên điện thoại" onSubmit={e => { searchSubmit(e); setMobile(false); }} className="mx-auto flex max-w-6xl gap-2 px-4 pb-3 lg:hidden">
        <label className="sr-only" htmlFor="header-mobile-search">Tìm tài liệu nhanh</label>
        <input id="header-mobile-search" type="search" enterKeyHint="search" value={search} onClick={() => { setPaletteInitialMode("documents"); setPaletteOpen(true); }} onChange={e => setSearch(e.target.value)} placeholder="Tìm tài liệu nhanh…" className="input-field min-w-0 flex-1"/>
        <button type="submit" className="btn-primary shrink-0"><UiIcon name="search" size={16}/>Tìm</button>
      </form>}
      {mobile&&<div ref={mobilePanel} id="mobile-navigation" className="edm-overlay-panel absolute inset-x-4 top-full mt-2 max-h-[calc(100dvh-100px)] space-y-3 overflow-y-auto p-4 lg:hidden"><nav aria-label="Điều hướng di động" className="flex flex-col gap-1">{token?<>{navItem("/","Trang chủ","home")}{navItem("/dashboard","Tổng quan","chart")}{navItem("/documents","Tài liệu","book")}{user?.role === "admin" && navItem("/admin","Quản trị","chart")}<button className="btn-secondary justify-start" onClick={logout}>Đăng xuất</button></>:<><Link className="nav-pill" href="/login">Đăng nhập</Link><Link className="btn-primary" href="/register">Tạo tài khoản</Link></>}</nav>{token&&<form onSubmit={searchSubmit} className="flex gap-2"><input aria-label="Tìm tài liệu trên di động" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Tìm tài liệu..." className="input-field"/><button className="btn-primary" type="submit" aria-label="Tìm kiếm"><UiIcon name="search" size={18}/></button></form>}</div>}
    </header>
    {focusMode && <div className="edm-focus-toolbar sticky top-0 z-50 flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface px-4 py-2">
      <div><strong className="text-sm text-primary">Focus Studio</strong><p className="text-xs text-muted">Space: lật thẻ · 1–4: đáp án · ←/→: đánh giá thẻ / chuyển trang · Esc: thoát</p></div>
      <div className="flex gap-2"><button type="button" className="btn-secondary text-xs" onClick={() => setPaletteOpen(true)}>Tìm nhanh · ⌘/Ctrl K</button><button type="button" className="btn-secondary text-xs" onClick={() => setFocusMode(false)}>Thoát tập trung</button></div>
    </div>}
    <main id="main-content" className={`min-w-0 mx-auto w-full ${focusMode ? "max-w-none px-3 py-4 sm:px-5" : "max-w-6xl px-4 py-3 sm:px-4"}`}>{children}</main>
    <footer hidden={focusMode} className="mt-12 border-t border-line/70 py-5 text-center text-xs text-muted dark:border-slate-800">EduMind AI · Không gian học tập cá nhân</footer>
    {paletteOpen && <CommandPalette documents={docs} initialMode={paletteInitialMode}/>}
    {evidence && <EvidenceDrawer/>}
    {focusMode && <Pomodoro/>}
  </div>;
}
