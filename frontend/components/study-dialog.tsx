"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useReducedMotion } from "@/components/motion-primitives";

/** Native modal semantics provide focus containment and restoration without global focus hacks. */
export function StudyDialog({ title, onClose, children, drawer = false }: {
  title: string; onClose: () => void; children: React.ReactNode; drawer?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [closing, setClosing] = useState(false);
  const reduced = useReducedMotion();
  const titleId = useId();
  const requestClose = useCallback(() => {
    if (timer.current) return;
    setClosing(true);
    if (reduced) { onClose(); return; }
    timer.current = setTimeout(onClose, 250);
  }, [onClose, reduced]);
  const latestClose = useRef(requestClose);
  latestClose.current = requestClose;
  useEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement;
    const cancel = (event: Event) => { event.preventDefault(); latestClose.current(); };
    dialog?.addEventListener("cancel", cancel);
    dialog?.showModal();
    return () => {
      if (timer.current) clearTimeout(timer.current);
      dialog?.removeEventListener("cancel", cancel);
      dialog?.close();
      if (opener instanceof HTMLElement && opener.isConnected && !document.querySelector("dialog[open]")) opener.focus({ preventScroll: true });
    };
  }, []);
  return <dialog ref={ref} aria-labelledby={titleId} data-closing={closing} className={drawer ? "edm-study-dialog edm-evidence-drawer" : "edm-study-dialog"}
    onKeyDown={event => { event.stopPropagation(); if (event.key === "Escape") { event.preventDefault(); requestClose(); } }}
    onCancel={event => { event.preventDefault(); requestClose(); }}
    onClose={event => {
      // Cleanup close events may arrive after Strict Mode has reopened this same DOM node.
      if (!event.currentTarget.open && ref.current?.isConnected) onClose();
    }} onClick={event => {
      if (event.target !== event.currentTarget) return;
      const box = event.currentTarget.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) requestClose();
    }}>
    <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-line bg-surface p-4 sm:p-5">
      <h2 id={titleId} className="text-lg font-bold text-fg">{title}</h2>
      <button type="button" className="btn-secondary shrink-0 !px-3 !py-2 text-xs" onClick={requestClose} aria-label="Đóng hộp thoại">Đóng · Esc</button>
    </div>
    <div className="space-y-4 p-4 sm:p-5">{children}</div>
  </dialog>;
}
