"use client";

import { useEffect, useState } from "react";
import { useStudy } from "@/components/study-provider";

/** Presentation of an already validated answer, not a simulated network stream. */
export function TypingText({ text }: { text: string }) {
  const { preferences } = useStudy();
  const [length, setLength] = useState(0);
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (query.matches || preferences.lowBandwidth) { setLength(text.length); return; }
    setLength(0);
    const step = Math.max(4, Math.ceil(text.length / 12));
    const timer = window.setInterval(() => setLength(previous => {
      const next = Math.min(text.length, previous + step);
      if (next === text.length) window.clearInterval(timer);
      return next;
    }), 24);
    const stop = () => { if (query.matches) { window.clearInterval(timer); setLength(text.length); } };
    query.addEventListener("change", stop);
    return () => { window.clearInterval(timer); query.removeEventListener("change", stop); };
  }, [text, preferences.lowBandwidth]);
  // Reserve the final geometry so progressive text never pushes citations around.
  return <span className="relative block"><span aria-hidden="true" className="invisible">{text}</span><span aria-hidden="true" className="absolute inset-0">{text.slice(0, length)}</span><span className="sr-only">{text}</span></span>;
}
