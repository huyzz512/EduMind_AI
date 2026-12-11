"use client";

import { useRef, type ReactNode, type Ref } from "react";
import { motion, useMotionValue, useTransform, useIsPresent } from "framer-motion";
import { useLibraryMotion, workspaceEase } from "@/components/library-motion";

/** Motion values update the drag stamps without re-rendering the study session. */
export function SwipeCard({ children, onRecall, ref }: {
  children: ReactNode; onRecall: (remembered: boolean) => void; ref?: Ref<HTMLDivElement>;
}) {
  const reduced = useLibraryMotion(), present = useIsPresent();
  const x = useMotionValue(0);
  const rotate = useTransform(x, [-160, 160], reduced ? [0, 0] : [-8, 8]);
  const remembered = useTransform(x, [10, 90], [0, 1]);
  const review = useTransform(x, [-90, -10], [1, 0]);
  const dragged = useRef(false);
  return <motion.div ref={ref} className="edm-swipe-card relative touch-pan-y" inert={!present} aria-hidden={!present || undefined}
    drag="x" dragConstraints={{ left: 0, right: 0 }} dragElastic={.8} dragMomentum={false}
    style={{ x, rotate }} initial={reduced ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
    variants={{ exit: (direction: "next" | "previous") => ({ opacity: 0,
      x: reduced ? 0 : Math.abs(x.get()) > 20 ? Math.sign(x.get()) * 200 : direction === "next" ? -100 : 100 }) }} exit="exit"
    transition={{ duration: reduced ? 0 : .2, ease: workspaceEase }}
    onPointerDownCapture={() => { dragged.current = false; }}
    onDragStart={() => { dragged.current = true; }}
    onDragEnd={(_, info) => {
      if (Math.abs(info.offset.x) > 60 || (Math.abs(info.offset.x) > 20 && Math.abs(info.velocity.x) > 500)) onRecall(info.offset.x > 0);
    }}
    onPointerCancel={() => { dragged.current = true; x.set(0); }}
    onClickCapture={event => { if (dragged.current && event.detail > 0) { event.preventDefault(); event.stopPropagation(); } }}>
    <motion.span aria-hidden="true" className="edm-swipe-label text-success" style={{ opacity: remembered }}>ĐÃ NHỚ</motion.span>
    <motion.span aria-hidden="true" className="edm-swipe-label text-warning" style={{ opacity: review }}>CẦN ÔN</motion.span>
    {children}
  </motion.div>;
}
