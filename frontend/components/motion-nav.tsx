"use client";
import { useLayoutEffect, useRef, type ComponentProps } from "react";

/** The anchors keep their native semantics and focus; the pill is decorative. */
export function MotionNav({ children, className = "", ...props }: ComponentProps<"nav">) {
  const ref = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const nav = ref.current;
    if (!nav) return;
    const update = () => {
      const active = nav.querySelector<HTMLElement>('[aria-current="page"]');
      if (!active) { nav.style.setProperty("--pill-opacity", "0"); return; }
      nav.style.setProperty("--pill-x", `${active.offsetLeft}px`);
      nav.style.setProperty("--pill-y", `${active.offsetTop}px`);
      nav.style.setProperty("--pill-w", `${active.offsetWidth}px`);
      nav.style.setProperty("--pill-h", `${active.offsetHeight}px`);
      nav.style.setProperty("--pill-opacity", "1");
    };
    update();
    const observer = new ResizeObserver(update); observer.observe(nav);
    const mutation = new MutationObserver(update); mutation.observe(nav, { subtree: true, attributes: true, attributeFilter: ["aria-current"] });
    void document.fonts?.ready.then(() => { if (nav.isConnected) update(); });
    return () => { observer.disconnect(); mutation.disconnect(); };
  }, [children]);
  return <nav {...props} ref={ref} className={`edm-motion-nav ${className}`}><span className="edm-sliding-pill" aria-hidden="true"/>{children}</nav>;
}
