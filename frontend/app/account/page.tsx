"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { AuthGuard } from "@/components/auth-guard";
import { useAuth } from "@/components/auth-provider";
import { api } from "@/lib/api";

function AccountSettings() {
  const {user,token,signOut}=useAuth();const router=useRouter();
  const [current,setCurrent]=useState(""),[next,setNext]=useState(""),[confirmation,setConfirmation]=useState("");
  const [show,setShow]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState("");const request=useRef<AbortController|null>(null);
  useEffect(()=>()=>request.current?.abort(),[]);
  async function submit(event:FormEvent) {
    event.preventDefault();if(!token||busy)return;setError("");
    if(next.length<12||next===current||next!==confirmation){setError("Mật khẩu mới cần ít nhất 12 ký tự, khác mật khẩu cũ và trùng với phần xác nhận.");return;}
    const controller=new AbortController();request.current=controller;setBusy(true);
    try{await api.changePassword(token,current,next,controller.signal);setCurrent("");setNext("");setConfirmation("");signOut();router.replace("/login?password=updated");}
    catch(error){if(!controller.signal.aborted)setError(error instanceof Error?error.message:"Chưa đổi được mật khẩu.");}
    finally{if(!controller.signal.aborted)setBusy(false);}
  }
  return <section className="panel mx-auto max-w-xl space-y-4"><div><p className="section-eyebrow">Tài khoản</p><h1 className="section-title mt-1">Mật khẩu & bảo mật</h1><p className="mt-2 break-words text-sm text-muted">{user?.email} · {user?.role==="admin"?"Quản trị viên":"Thành viên"}</p></div>
    <p className="soft-note">Nếu trình duyệt cảnh báo mật khẩu đã bị lộ, hãy đặt mật khẩu dài và riêng cho tài khoản này. Sau khi đổi, cập nhật mật khẩu đã lưu trong trình duyệt. Mọi phiên đăng nhập cũ sẽ được thu hồi.</p>
    <form className="space-y-4" onSubmit={event=>void submit(event)}>
      <div><label className="input-label" htmlFor="account-current">Mật khẩu hiện tại</label><input id="account-current" className="input-field" type={show?"text":"password"} autoComplete="current-password" value={current} onChange={event=>setCurrent(event.target.value)} required maxLength={128}/></div>
      <div><label className="input-label" htmlFor="account-new">Mật khẩu mới</label><input id="account-new" className="input-field" type={show?"text":"password"} autoComplete="new-password" value={next} onChange={event=>setNext(event.target.value)} required minLength={12} maxLength={128}/><p className="mt-1 text-xs leading-6 text-muted">Dùng ít nhất 12 ký tự hoặc mật khẩu ngẫu nhiên do trình quản lý mật khẩu tạo.</p></div>
      <div><label className="input-label" htmlFor="account-confirm">Nhập lại mật khẩu mới</label><input id="account-confirm" className="input-field" type={show?"text":"password"} autoComplete="new-password" value={confirmation} onChange={event=>setConfirmation(event.target.value)} required minLength={12} maxLength={128}/></div>
      <label className="flex min-h-10 items-center gap-2 text-sm"><input type="checkbox" checked={show} onChange={event=>setShow(event.target.checked)}/> Hiện mật khẩu</label>
      {error&&<p role="alert" className="soft-note text-danger">{error}</p>}<button type="submit" className="btn-primary" disabled={busy}>{busy?"Đang đổi mật khẩu...":"Đổi mật khẩu và đăng nhập lại"}</button>
    </form>
  </section>;
}
export default function AccountPage(){return <AuthGuard><AccountSettings/></AuthGuard>;}
