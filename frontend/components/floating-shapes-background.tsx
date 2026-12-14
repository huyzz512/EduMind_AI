"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import styles from "./floating-shapes-background.module.css";

type Shape = {
  kind: "circle" | "square" | "triangle";
  size: number;
  left: number;
  duration: number;
  delay: number;
  drift: number;
  color: string;
  opacity: number;
};

// A fixed sample of scattered values keeps SSR/hydration and route changes stable.
// The first seven cover the entire viewport and remain visible on mobile.
export const FLOATING_SHAPES: readonly Shape[] = [
  { kind: "circle",   size: 16, left: 3,  duration: 12, delay: -4,  drift: 18,  color: "#7C3AED", opacity: .22 },
  { kind: "square",   size: 24, left: 18, duration: 15, delay: -11, drift: -26, color: "#A78BFA", opacity: .29 },
  { kind: "triangle", size: 38, left: 32, duration: 19, delay: -7,  drift: 24,  color: "#4F46E5", opacity: .25 },
  { kind: "circle",   size: 58, left: 46, duration: 26, delay: -21, drift: -16, color: "#F472B6", opacity: .30 },
  { kind: "square",   size: 20, left: 60, duration: 14, delay: -2,  drift: 30,  color: "#4F46E5", opacity: .36 },
  { kind: "triangle", size: 48, left: 74, duration: 24, delay: -17, drift: -22, color: "#7C3AED", opacity: .24 },
  { kind: "square",   size: 64, left: 89, duration: 28, delay: -24, drift: 14,  color: "#A78BFA", opacity: .21 },
  { kind: "circle",   size: 32, left: 10, duration: 18, delay: -9,  drift: -30, color: "#4F46E5", opacity: .34 },
  { kind: "triangle", size: 52, left: 25, duration: 25, delay: -19, drift: 20,  color: "#F472B6", opacity: .27 },
  { kind: "square",   size: 18, left: 39, duration: 13, delay: -5,  drift: -12, color: "#7C3AED", opacity: .32 },
  { kind: "circle",   size: 44, left: 53, duration: 22, delay: -15, drift: 28,  color: "#A78BFA", opacity: .23 },
  { kind: "square",   size: 60, left: 67, duration: 27, delay: -22, drift: -24, color: "#F472B6", opacity: .28 },
  { kind: "triangle", size: 28, left: 81, duration: 16, delay: -13, drift: 16,  color: "#7C3AED", opacity: .38 },
  { kind: "circle",   size: 36, left: 96, duration: 20, delay: -18, drift: -18, color: "#4F46E5", opacity: .26 },
];

const DARK_COLORS = ["#A78BFA", "#818CF8", "#F472B6"];
type ShapeStyle = CSSProperties & Record<`--${string}`, string | number>;

/** Decorative only: no timers, animation frames, requests or document content. */
export function FloatingShapesBackground() {
  const background = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const syncVisibility = () => {
      if (background.current) background.current.dataset.paused = String(document.hidden);
    };
    syncVisibility();
    document.addEventListener("visibilitychange", syncVisibility);
    return () => document.removeEventListener("visibilitychange", syncVisibility);
  }, []);

  return <div ref={background} aria-hidden="true" data-paused="false"
    className={`edm-ambient-bg ${styles.background}`}>
    {FLOATING_SHAPES.map((shape, index) => <div key={index} data-shape={shape.kind}
      className={`${styles.shape} ${styles[shape.kind]}`}
      style={{
        "--size": `${shape.size}px`, "--left": `${shape.left}%`,
        "--duration": `${shape.duration}s`, "--delay": `${shape.delay}s`,
        "--drift": `${shape.drift}px`, "--color": shape.color,
        "--dark-color": DARK_COLORS[index % DARK_COLORS.length], "--opacity": shape.opacity,
      } as ShapeStyle}>
      {shape.kind === "triangle" && <svg viewBox="0 0 64 64" focusable="false" aria-hidden="true">
        <path d="M32 4 60 60H4Z" fill="currentColor" fillOpacity=".06"
          stroke="currentColor" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
      </svg>}
    </div>)}
  </div>;
}
