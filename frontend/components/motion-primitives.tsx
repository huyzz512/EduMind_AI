"use client";

import { useEffect, useState } from "react";
import { dataSaving } from "@/lib/study-preferences";

/** Default to reduced motion until the browser preference is known (SSR safe). */
export function useReducedMotion() {
  const [reduced, setReduced] = useState(true);
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(query.matches || dataSaving());
    update();
    query.addEventListener("change", update);
    window.addEventListener("edumind:display-changed", update);
    return () => { query.removeEventListener("change", update); window.removeEventListener("edumind:display-changed", update); };
  }, []);
  return reduced;
}

export function CountUp({ value, decimals = 0, suffix = "" }: { value: number | null; decimals?: number; suffix?: string }) {
  const reduced = useReducedMotion();
  const [display, setDisplay] = useState(value ?? 0);
  useEffect(() => {
    if (value === null || reduced) return;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 300);
      setDisplay(value * (1 - (1 - t) ** 3));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value, reduced]);
  const format = (n: number) => n.toLocaleString("vi-VN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
  return <span className="tabular-nums"><span className="sr-only">{value === null ? "Chưa có dữ liệu" : format(value)}</span><span aria-hidden="true">{value === null ? "—" : format(reduced ? value : display)}</span></span>;
}

/** Only visualizes measured values; the label always exposes the final server value. */
export function MasteryBar({ value, label }: { value: number; label: string }) {
  const [entered, setEntered] = useState(false);
  const percent = Math.round(Math.max(0, Math.min(1, value)) * 100);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setEntered(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  return <div className="edm-mastery-track" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
    <div className="edm-mastery-fill" style={{ transform: `scaleX(${entered ? percent / 100 : 0})` }}/>
  </div>;
}

export function LoadingSkeleton({ label, className = "" }: { label: string; className?: string }) {
  return <div role="status" className={`edm-skeleton rounded-2xl border border-line bg-surface-2 p-5 ${className}`}>
    <span className="sr-only">{label}</span><div aria-hidden="true" className="space-y-4"><div className="h-4 w-2/3 rounded-full bg-surface-3"/><div className="h-4 w-full rounded-full bg-surface-3"/><div className="h-4 w-1/2 rounded-full bg-surface-3"/></div>
  </div>;
}
