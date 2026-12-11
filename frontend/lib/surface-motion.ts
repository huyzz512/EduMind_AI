import type { PointerEvent } from "react";
import { dataSaving } from "@/lib/study-preferences";

export function motionAllowed() { return !dataSaving() && !window.matchMedia("(prefers-reduced-motion: reduce)").matches; }
const frames = new WeakMap<HTMLElement, number>();
/** Coalesced pointer paint, no React state update on mouse movement. */
export function spotlightPointer(event: PointerEvent<HTMLElement>) {
  const element = event.currentTarget;
  if (event.pointerType !== "mouse" || !motionAllowed()) return;
  cancelAnimationFrame(frames.get(element) ?? 0);
  const { clientX, clientY } = event;
  frames.set(element, requestAnimationFrame(() => {
    if (!element.isConnected) return;
    const box = element.getBoundingClientRect();
    element.style.setProperty("--spot-x", `${clientX - box.left}px`);
    element.style.setProperty("--spot-y", `${clientY - box.top}px`);
  }));
}
