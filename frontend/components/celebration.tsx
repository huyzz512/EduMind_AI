"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { dataSaving } from "@/lib/study-preferences";

/** One bounded, decorative canvas. No dependency, network request or persistent RAF loop. */
export function Celebration({ eventId }: { eventId: string | null }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  useEffect(() => {
    if (!eventId || !canvas.current || dataSaving() || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const element = canvas.current, ctx = element.getContext("2d");
    if (!ctx) return;
    const width = Math.min(window.innerWidth, 1440), height = Math.min(window.innerHeight, 900);
    element.width = width; element.height = height;
    const particles = Array.from({ length: 48 }, (_, index) => ({ x: width / 2, y: height * .3,
      vx: (Math.random() - .5) * 350, vy: -100 - Math.random() * 200, color: ["#8b5cf6", "#2dd4bf", "#fbbf24"][index % 3] }));
    let frame = 0, started = 0;
    const draw = (now: number) => {
      if (!started) started = now;
      const t = (now - started) / 1000;
      ctx.clearRect(0, 0, width, height);
      if (t > 1.2 || dataSaving() || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      ctx.globalAlpha = Math.max(0, 1 - t / 1.2);
      for (const p of particles) { ctx.fillStyle = p.color; ctx.fillRect(p.x + p.vx * t, p.y + p.vy * t + 350 * t * t, 5, 8); }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(frame); ctx.clearRect(0, 0, width, height); };
  }, [eventId, mounted]);
  return mounted ? createPortal(<canvas ref={canvas} className="edm-confetti" aria-hidden="true"/>, document.body) : null;
}
