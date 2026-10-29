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
export type CitedAnswer = {
  answer: string;
  citations: { chunk_id: string; page_from: number; page_to: number }[];
  context: RetrievalSearchResponse["context"];
  embedding_mode: "real_model";
  llm_mode: "real_model";
};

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
export type ArtifactType = "summary" | "flashcard" | "mindmap" | "mcq";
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
  quality_components?: Partial<Record<"grounding" | "completeness" | "consistency" | "coverage" | "uniqueness" | "format_validity", number | null>>;
  payload: LearningPayload | null; evidence_ids: string[];
};

// Step 9: public quiz questions DO NOT contain correct_option_id / explanation.
export type QuizOption = { option_id: string; text: string };
export type QuizQuestion = { item_id: string; question_id: string; question_text: string; position: number; options: QuizOption[] };
export type QuizSession = { id: string; document_id: string; status: "in_progress" | "submitted"; total_questions: number;
  created_at: string; selection_status: string; selection_fallback_reasons: string[]; questions: QuizQuestion[] };
export type GradedQuizAnswer = { item_id: string; question_id: string; selected_option_id: string;
  correct_option_id: string; is_correct: boolean; explanation: string; evidence_ids: string[];
  concept_id: string; mastery_next: number; mastery_category: string };
export type QuizResult = { id: string; document_id: string; total_questions: number; correct_count: number;
  score_percent: number; parameter_version: string; answers: GradedQuizAnswer[] };
export type QuizHistory = { id: string; document_id: string; status: string; total_questions: number;
  correct_count: number | null; created_at: string; submitted_at: string | null };
export type MasteryRecord = { concept_id: string; mastery: number; mastery_category: "weak" | "medium" | "strong";
  parameter_version: string; updated_at: string };
export type QuizRecommendation = { selected_question_ids: string[]; status: string;
  requested_counts: Record<string, number>; actual_counts: Record<string, number>; fallback_reasons: string[] };

// Step 10: read-only personal learning dashboard. Null = no Quiz data yet.
export type DashboardSummary = {
  total_documents: number;
  processed_documents: number;
  completed_quizzes: number;
  total_questions_answered: number;
  correct_answers: number;
  accuracy_percent: number | null;
  average_quiz_score_percent: number | null;
  latest_quiz_score_percent: number | null;
};
export type DashboardQuizPoint = {
  session_id: string;
  document_id: string;
  document_name: string;
  submitted_at: string;
  correct_count: number;
  total_questions: number;
  score_percent: number;
};
export type DashboardMasteryCounts = {
  weak: number;
  medium: number;
  strong: number;
  total: number;
};
export type DashboardFocusConcept = {
  concept_id: string;
  mastery: number;
  category: "weak" | "medium" | "strong";
  updated_at: string;
};
export type StudentDashboard = {
  summary: DashboardSummary;
  score_trend: DashboardQuizPoint[];
  recent_quizzes: DashboardQuizPoint[];
  mastery_distribution: DashboardMasteryCounts;
  focus_concepts: DashboardFocusConcept[];
  bkt_parameter_versions: string[];
  generated_at: string;
};
