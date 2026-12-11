"use client";

import { useStudy } from "@/components/study-provider";
import type { EvidenceTarget } from "@/lib/reader-navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { api } from "@/lib/api";
import type { SourceReference } from "@/lib/types";

export function EvidenceButton({ target, className = "", label = "Xem dẫn chứng gốc" }: { target: EvidenceTarget; className?: string; label?: string }) {
  const { openEvidence } = useStudy();
  const { token } = useAuth();
  const [sources, setSources] = useState<SourceReference[]>([]);
  const evidenceKey = target.evidenceIds?.join("\0");
  useEffect(() => {
    setSources([]);
    if (!token || !target.artifactId) return;
    const controller = new AbortController();
    const allowed = new Set(evidenceKey?.split("\0") ?? []);
    void api.artifactSources(token, target.documentId, target.artifactId, controller.signal).then(result => {
      if (!controller.signal.aborted) setSources(result.references.filter(ref => !allowed.size || allowed.has(ref.evidence_id)));
    }).catch(() => { /* Drawer exposes a recoverable loading error when opened. */ });
    return () => controller.abort();
  }, [token, target.documentId, target.artifactId, evidenceKey]);
  return sources.length ? <span className="inline-flex flex-wrap gap-2">{sources.map(ref => <button key={ref.evidence_id} type="button" className={`btn-secondary text-xs ${className}`}
    aria-label={`${label} · Trang ${ref.page_from}${typeof ref.chunk_index === "number" ? ` · Đoạn #${ref.chunk_index + 1}` : ""}`}
    onClick={() => openEvidence({ ...target, evidenceIds: [ref.evidence_id], source: ref.reader_target ?? { page: ref.page_from, quote: ref.quote, chunkId: ref.source_chunk_id } })}>
    [Trang {ref.page_from}{typeof ref.chunk_index === "number" ? ` • Đoạn #${ref.chunk_index + 1}` : ""}]
  </button>)}</span> : <button type="button" className={`btn-secondary text-xs ${className}`} onClick={() => openEvidence(target)}>{label}</button>;
}
