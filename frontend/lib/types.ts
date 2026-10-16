/** Dinh dang DUOC doi chieu truc tiep voi Pydantic schema cua Backend buoc 4/5. */
export type User = {
  id: string;
  email: string;
  full_name: string;
  role: "user" | "admin";
  is_active: boolean;
  created_at: string;
};

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
};

export type DocumentItem = {
  id: string;
  original_filename: string;
  status: string;
  page_count: number | null;
};

export type UploadResponse = {
  document_id: string;
  job_id: string;
  status: string;
  duplicate: boolean;
};

export type ProcessingJob = {
  id: string;
  document_id: string;
  status: string;
  stage: string | null;
  attempt_count: number;
  error_code: string | null;
  error_message: string | null;
  diagnostics: Record<string, unknown>;
};

export type DocumentPage = {
  page_number: number;
  raw_text: string;
  cleaned_text: string | null;
  needs_ocr: boolean;
  diagnostics: Record<string, unknown>;
};

export type DocumentChunk = {
  id: string;
  chunk_index: number;
  text: string;
  heading: string | null;
  page_from: number;
  page_to: number;
  source_block_ids: unknown[];
  source_spans: unknown[];
};

// Source-preserving Retrieval/RAG response. No answer generation in Step 7.
export type IndexResponse = {
  document_id: string;
  status: "indexed" | "already_indexed";
  chunks_indexed: number;
  embedding_mode: "fixture_test" | "real_model";
  index_key: string;
};
export type RetrievalSearchResponse = {
  generated_answer: null;
  embedding_mode: "fixture_test" | "real_model";
  context: {
    status: "ready" | "insufficient_context";
    token_count: number;
    passages: {
      retrieval_rank: number;
      similarity_score: number;
      chunk: { chunk_id: string; page_from: number; page_to: number; text: string; };
    }[];
    evidence_references: unknown[];
    warnings: string[];
  };
};

// Step 8 - derived from LearningArtifactResponse in FastAPI.
export type ArtifactType = "summary" | "flashcard" | "mindmap";
export type SummaryPayload = {
  kind: "summary"; title: string; topic: string; summary_text: string;
  key_points: string[]; concept_ids: string[]; evidence_ids: string[];
};
export type FlashcardPayload = {
  kind: "flashcard"; flashcard_id: string; front: string; back: string;
  concept_id: string; difficulty: string; evidence_ids: string[];
};
export type MindmapPayload = {
  kind: "mindmap";
  nodes: { node_id: string; label: string; concept_id: string; evidence_ids: string[] }[];
  edges: { source: string; target: string; label: string; evidence_ids: string[] }[];
};
export type LearningPayload = SummaryPayload | FlashcardPayload | MindmapPayload;
export type LearningArtifact = {
  id: string; document_id: string; artifact_type: ArtifactType;
  status: "accepted" | "needs_review" | "rejected";
  mode: "fixture_test" | "real_model";
  topic: string; query: string; created_at: string; dqs: number | null;
  warnings: string[]; rejection_reasons: string[];
  payload: LearningPayload | null; evidence_ids: string[];
};
