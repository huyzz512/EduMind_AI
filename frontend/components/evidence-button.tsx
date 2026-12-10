"use client";

import { useStudy } from "@/components/study-provider";
import type { EvidenceTarget } from "@/lib/reader-navigation";

export function EvidenceButton({ target, className = "" }: { target: EvidenceTarget; className?: string }) {
  const { openEvidence } = useStudy();
  return <button type="button" className={`btn-secondary text-xs ${className}`} onClick={() => openEvidence(target)}>Xem dẫn chứng gốc</button>;
}
