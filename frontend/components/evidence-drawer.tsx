"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { useStudy } from "@/components/study-provider";
import { StudyDialog } from "@/components/study-dialog";
import { DocumentReader } from "@/components/document-reader";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { api, ApiError } from "@/lib/api";
import type { DocumentChunk, DocumentItem, DocumentPage, SourceReference } from "@/lib/types";

export function EvidenceDrawer() {
  const { token, signOut } = useAuth();
  const { evidence, closeEvidence } = useStudy();
  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [pages, setPages] = useState<DocumentPage[]>([]);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [references, setReferences] = useState<SourceReference[]>([]);
  const [selected, setSelected] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!token || !evidence) return;
    const controller = new AbortController();
    setLoading(true); setError(""); setSelected(0); setReferences([]); setDoc(null); setChunks([]);
    void Promise.all([
      api.getDocument(token, evidence.documentId, controller.signal),
      api.getPages(token, evidence.documentId, controller.signal),
      api.getChunks(token, evidence.documentId, controller.signal),
      evidence.artifactId ? api.artifactSources(token, evidence.documentId, evidence.artifactId, controller.signal) : Promise.resolve(null),
    ]).then(([document, rows, chunkRows, sources]) => {
      if (controller.signal.aborted) return;
      setDoc(document); setPages(rows); setChunks(chunkRows);
      setReferences((sources?.references ?? []).filter(ref => !evidence.evidenceIds?.length || evidence.evidenceIds.includes(ref.evidence_id)));
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) signOut();
      else setError(error instanceof Error ? error.message : "Không tải được dẫn chứng gốc.");
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [token, evidence, attempt, signOut]);
  if (!evidence) return null;
  const ref = references[selected];
  const target = ref ? { ...(ref.reader_target ?? { page: ref.page_from, quote: ref.quote, chunkId: ref.source_chunk_id }), nonce: selected + attempt } : evidence.source;
  return <StudyDialog title={evidence.title ?? "Dẫn chứng gốc · Split-View"} onClose={closeEvidence} drawer>
    {loading ? <LoadingSkeleton label="Đang tải dẫn chứng gốc..." className="min-h-48"/> : error ?
      <div role="alert" className="soft-note"><p>{error}</p><button type="button" className="btn-secondary mt-3" onClick={() => setAttempt(value => value + 1)}>Thử tải lại dẫn chứng</button></div> : doc && <>
      <p className="text-sm font-semibold text-fg">{doc.original_filename}</p>
      {references.length > 1 && <div className="flex flex-wrap gap-2" role="group" aria-label="Chọn đoạn dẫn chứng">
        {references.map((source, index) => <button key={source.evidence_id} type="button" className="btn-secondary text-xs" aria-pressed={index === selected} onClick={() => setSelected(index)}>Nguồn {index + 1} · Trang {source.page_from}</button>)}
      </div>}
      {!target && <p role="status" className="soft-note">Học liệu cũ chưa lưu tọa độ dẫn chứng. Bạn có thể đối chiếu PDF bên dưới; hệ thống không suy đoán trang hoặc trích dẫn.</p>}
      {target?.quote && <blockquote className="edm-source-quote rounded-xl border border-primary/30 bg-primary-soft p-4 text-sm leading-7" key={`${target.page}:${target.nonce ?? 0}`}>
        <p className="mb-2 text-xs font-semibold text-primary">Đoạn nguồn · Trang {ref?.page_from ?? target.page}{ref && ref.page_to !== ref.page_from ? `–${ref.page_to}` : ""}</p>{ref?.quote ?? target.quote}
      </blockquote>}
      <DocumentReader documentId={evidence.documentId} pages={pages} chunks={chunks} pageCount={doc.page_count} target={target} compact persistProgress={false}/>
    </>}
  </StudyDialog>;
}
