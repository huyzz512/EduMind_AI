"use client";
import { useEffect, useRef, type RefObject } from "react";

/** Shared dismissal for header panels; never steals focus after an outside click. */
export function useDismissibleLayer(open: boolean, onClose: () => void,
  container: RefObject<HTMLElement | null>, trigger?: RefObject<HTMLElement | null>) {
  const latestClose = useRef(onClose);
  latestClose.current = onClose;
  useEffect(() => {
    if (!open) return;
    const inside = (target: EventTarget | null) => target instanceof Node &&
      (container.current?.contains(target) || trigger?.current?.contains(target));
    const outside = (event: Event) => { if (!inside(event.target)) latestClose.current(); };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault(); latestClose.current(); trigger?.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open, container, trigger]);
}
