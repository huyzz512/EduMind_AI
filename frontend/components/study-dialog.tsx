"use client";
import { useEffect, useId, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useLibraryMotion, workspaceEase } from "@/components/library-motion";

/** Native top-layer focus/Escape semantics; Framer owns only entrance/exit. */
export function StudyDialog({ title, onClose, children, drawer = false, variant = "default" }: {
  title: string; onClose: () => void; children: React.ReactNode | ((dismiss: () => void) => React.ReactNode);
  drawer?: boolean; variant?: "default" | "palette";
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [closing, setClosing] = useState(false);
  const closingRef = useRef(false);
  const reduced = useLibraryMotion();
  const titleId = useId();
  const requestClose = () => {
    if (closingRef.current) return;
    closingRef.current = true;
    if (reduced) onClose(); else setClosing(true);
  };
  const latestClose = useRef(requestClose); latestClose.current = requestClose;
  useEffect(() => {
    const dialog = ref.current, opener = document.activeElement;
    const cancel = (event: Event) => { event.preventDefault(); latestClose.current(); };
    dialog?.addEventListener("cancel", cancel); dialog?.showModal();
    return () => {
      dialog?.removeEventListener("cancel", cancel); dialog?.close();
      if (opener instanceof HTMLElement && opener.isConnected && !document.querySelector("dialog[open]")) opener.focus({ preventScroll: true });
    };
  }, []);
  return <AnimatePresence onExitComplete={onClose}>{!closing && <motion.dialog key="study-dialog" ref={ref}
    aria-labelledby={titleId} data-closing={closing} data-motion="true"
    initial={reduced ? false : { opacity: 0, x: drawer ? 28 : 0, y: drawer ? 0 : 8 }}
    animate={{ opacity: 1, x: 0, y: 0 }} exit={{ opacity: 0, x: drawer ? 28 : 0, y: drawer ? 0 : 8 }}
    transition={{ duration: reduced ? 0 : .25, ease: workspaceEase }}
    className={`edm-study-dialog${drawer ? " edm-evidence-drawer" : variant === "palette" ? " edm-command-palette" : ""}`}
    onKeyDown={event => { event.stopPropagation(); if (event.key === "Escape") { event.preventDefault(); requestClose(); } }}
    onCancel={event => { event.preventDefault(); requestClose(); }}
    onClose={event => { if (!event.currentTarget.open && !closingRef.current && ref.current?.isConnected) onClose(); }}
    onClick={event => {
      if (event.target !== event.currentTarget) return;
      const box = event.currentTarget.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) requestClose();
    }}>
    {variant === "palette" ? <h2 id={titleId} className="sr-only">{title}</h2> : <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-line bg-surface p-3 sm:p-4">
      <h2 id={titleId} className="text-base font-bold text-fg">{title}</h2>
      <button type="button" className="btn-secondary shrink-0 !px-3 !py-2 text-xs" onClick={requestClose} aria-label="Đóng hộp thoại">Đóng · Esc</button>
    </div>}
    <div className={variant === "palette" ? undefined : "space-y-3 p-3 sm:p-4"}>{typeof children === "function" ? children(requestClose) : children}</div>
  </motion.dialog>}</AnimatePresence>;
}
