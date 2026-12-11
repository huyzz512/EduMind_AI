"use client";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import confetti from "canvas-confetti";
import { useReducedMotion } from "@/components/motion-primitives";

/** Isolated canvas: cleanup never resets another feature's celebration. */
export function Celebration({ eventId }: { eventId: string | null }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [mounted, setMounted] = useState(false);
  const played = useRef<string | null>(null);
  const reduced = useReducedMotion(); // Includes StudyProvider's data saver.
  useEffect(() => setMounted(true), []);
  useEffect(() => {
    if (!eventId || !canvas.current || reduced || played.current === eventId) return;
    played.current = eventId;
    const fire = confetti.create(canvas.current, { resize: true, useWorker: false });
    void fire({ particleCount: 64, spread: 72, startVelocity: 34, gravity: 1.05,
      ticks: 90, origin: { x: .5, y: .35 }, colors: ["#8b5cf6", "#2dd4bf", "#fbbf24"],
      shapes: ["square", "circle"], disableForReducedMotion: true });
    return () => fire.reset();
  }, [eventId, mounted, reduced]);
  return mounted ? createPortal(<canvas ref={canvas} className="edm-confetti" aria-hidden="true"/>, document.body) : null;
}
