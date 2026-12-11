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
      vx: (Math.random() - .5) * 480, vy: -100 - Math.random() * 260,
      angle: Math.random() * Math.PI, spin: (Math.random() - .5) * 12, shape: index % 3,
      color: ["#8b5cf6", "#2dd4bf", "#fbbf24"][index % 3] }));
    let frame = 0, started = 0, previous = 0;
    const draw = (now: number) => {
      if (!started) started = now;
      const t = (now - started) / 1000;
      const dt = previous ? Math.min(.032, (now - previous) / 1000) : 0; previous = now;
      ctx.clearRect(0, 0, width, height);
      if (t > 1.2 || dataSaving() || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      ctx.globalAlpha = Math.max(0, 1 - t / 1.2);
      for (const p of particles) {
        p.vy += 700 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.angle += p.spin * dt;
        p.vx *= Math.pow(.985, dt * 60);
        if (p.y > height - 10) { p.y = height - 10; p.vy = -Math.abs(p.vy) * .32; }
        ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.angle); ctx.fillStyle = p.color;
        if (p.shape === 0) { ctx.beginPath(); ctx.arc(0, 0, 3, 0, Math.PI * 2); ctx.fill(); }
        else ctx.fillRect(-3, -4, p.shape === 1 ? 6 : 3, p.shape === 1 ? 8 : 13);
        ctx.restore();
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(frame); ctx.clearRect(0, 0, width, height); };
  }, [eventId, mounted]);
  return mounted ? createPortal(<canvas ref={canvas} className="edm-confetti" aria-hidden="true"/>, document.body) : null;
}
