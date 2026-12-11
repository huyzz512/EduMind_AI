"use client";

import { useEffect, useRef, useState } from "react";

/** Wall-clock deadlines stay correct in background tabs; leaving Focus unmounts the timer. */
export function Pomodoro() {
  const [remaining, setRemaining] = useState(25 * 60);
  const [running, setRunning] = useState(false);
  const deadline = useRef(0);
  useEffect(() => {
    if (!running) return;
    const tick = () => {
      const left = Math.max(0, Math.ceil((deadline.current - Date.now()) / 1000));
      setRemaining(left);
      if (!left) setRunning(false);
    };
    tick();
    const timer = window.setInterval(tick, 500);
    document.addEventListener("visibilitychange", tick);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", tick); };
  }, [running]);
  return <aside className="edm-pomodoro" aria-label="Đồng hồ Pomodoro">
    <span className="text-xs font-semibold text-muted">Pomodoro</span>
    <strong className="text-xl tabular-nums" role="timer" aria-label="Thời gian tập trung còn lại">{Math.floor(remaining / 60).toString().padStart(2, "0")}:{(remaining % 60).toString().padStart(2, "0")}</strong>
    <button type="button" className="btn-secondary text-xs" onClick={() => {
      if (running) { setRemaining(Math.max(0, Math.ceil((deadline.current - Date.now()) / 1000))); setRunning(false); }
      else { deadline.current = Date.now() + (remaining || 1500) * 1000; setRemaining(remaining || 1500); setRunning(true); }
    }}>{running ? "Tạm dừng" : remaining ? "Bắt đầu" : "Phiên mới"}</button>
    <button type="button" className="text-xs underline" onClick={() => { setRunning(false); setRemaining(1500); }}>Đặt lại</button>
    {!remaining && <span role="status" className="text-xs text-success">Đã xong phiên. Nghỉ ngắn nhé!</span>}
  </aside>;
}
