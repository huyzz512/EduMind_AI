/** Dinh dang DUOC doi chieu truc tiep voi Pydantic schema cua Backend buoc 4/5. */
export type User = {
  id: string;
  email: string;
  full_name: string;
  role: "user" | "admin";
  is_active: boolean;
  created_at: string;
};

export type PageQuality = { page_number: number; needs_ocr: boolean; character_count: number;
  broken_character_count: number; extraction_confidence: number | null; character_integrity: number | null;
  warnings: string[]; cleaning_change_count: number | null; extraction_method: string | null };
export type DataStageState = "done" | "running" | "pending" | "partial" | "failed";
export type DocumentQualityReport = { report_version: string; document_id: string; source_revision: string;
  page_count: number | null; stored_pages: number; chunk_count: number; valid_chunks: number;
  invalid_chunks: number; duplicate_chunks: number; embedded_chunks: number; knowledge_units: number;
  quality: { accepted: number; rejected: number; needs_review: number; v1_artifacts: Record<string,number>; v2_decisions: Record<string,number> };
  warning_counts: Record<string,number>; pages: PageQuality[]; stages: {id:string;state:DataStageState}[]; limitations: string[] };
export type ContentReviewTarget = { type: "artifact" | "quiz_item"; id: string };
export type ContentReviewReason = "knowledge_error" | "text_formula_error" | "ambiguous_answer";
export type ContentReviewRecord = {id:string;reason:ContentReviewReason;suggestion:string;status:"pending"|"verified"|"dismissed";
  created_at:string;reviewed_at:string|null;verified_note:string|null;published_version:number|null;is_current:boolean};
export type ContentReviewHistory = {target_revision:string;version:string;mode:"fixture_test"|"real_model";
  verification:"verified_note"|"ai_generated";history:ContentReviewRecord[]};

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
  cleaned_text: string | null; display_text?: string;
  needs_ocr: boolean;
  diagnostics: Record<string, unknown>;
};

export type DocumentChunk = {
  id: string;
  chunk_index: number; display_text?: string;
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
  generation_scope?: {kind: string; knowledge_unit_id: string; concept_id: string} | null;
};

// Step 9: public quiz questions DO NOT contain correct_option_id / explanation.
export type QuizOption = { option_id: string; text: string };
export type QuizQuestion = { item_id: string; question_id: string; question_text: string; position: number; options: QuizOption[] };
export type QuizSession = { id: string; document_id: string; status: "in_progress" | "submitted"; total_questions: number;
  created_at: string; selection_status: string; selection_fallback_reasons: string[]; questions: QuizQuestion[] };
export type GradedQuizAnswer = { item_id: string; question_id: string; selected_option_id: string;
  source_artifact_id?: string | null;
  correct_option_id: string; is_correct: boolean; explanation: string; evidence_ids: string[];
  concept_id: string; mastery_next: number; mastery_category: string };
export type QuizResult = { id: string; document_id: string; total_questions: number; correct_count: number;
  score_percent: number; parameter_version: string; answers: GradedQuizAnswer[] };
export type QuizHistory = { id: string; document_id: string; status: string; total_questions: number;
  correct_count: number | null; created_at: string; submitted_at: string | null };
export type MasteryRecord = { concept_id: string; mastery: number; mastery_category: "weak" | "medium" | "strong";
  parameter_version: string; updated_at: string };
export type ReviewTarget = { document_id: string; concept_id: string; topic: string; mastery: number; category: "weak" | "medium" | "strong" };
export type SourceReference = { evidence_id: string; document_id: string; source_chunk_id: string; chunk_index?: number; quote: string; page_from: number; page_to: number;
  reader_target?: { page: number; quote: string; chunkId: string; rawStart: number; rawEnd: number } };
export type StudyActivity = { timezone: string; current_streak: number; longest_streak: number; xp: number;
  days: { date: string; count: number }[]; badges: { id: string; label: string; earned: boolean; criterion: string }[]; xp_rule: string };
export type ArtifactSources = { references: SourceReference[]; status: "ready" | "source_metadata_unavailable" };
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
  activity?: StudyActivity;
  summary: DashboardSummary;
  score_trend: DashboardQuizPoint[];
  recent_quizzes: DashboardQuizPoint[];
  mastery_distribution: DashboardMasteryCounts;
  focus_concepts: DashboardFocusConcept[];
  bkt_parameter_versions: string[];
  generated_at: string;
};

// V2 preview contracts. These never replace the v1 learning / Quiz types.
export type V2JobType = "document_preflight" | "knowledge_prepare" | "learning_generate";
export type V2GenerationKind = "qa" | "summary" | "flashcard" | "mindmap" | "mcq";
export type V2PipelineStatus = {
  document_id: string; document_hash: string; serving: "v1";
  queue_preview_enabled: boolean; preparation_enabled: boolean;
  generation_enabled: boolean; feature_flag_enabled: boolean; state: string;
  worker_online: boolean;
  qa_preview_enabled: boolean; reranker_configured: boolean; qa_worker_online: boolean;
};
export type V2Job = {
  id: string; document_id: string; job_type: V2JobType;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  stage: string | null; progress_percent: number; attempts: number;
  retry_count: number; cancel_requested: boolean;
  error: { code?: string; safe_detail?: string; retryable?: boolean } | null;
  result: { status?: string; artifact_type?: V2GenerationKind;
    requested?: number; accepted?: number; missing?: number; abstained?: boolean;
    review_required?: number; units_valid?: number; evidence_verified?: number } | null;
};
export type V2Preparation = {
  id: string; status: string; pipeline_version: string; document_hash: string;
  unit_count: number; evidence_count: number;
};
export type V2Summary = { kind: "summary"; title: string; outline: string[];
  chapters: { chapter: string; text: string; claim_ids: string[] }[]; display_content: string };
export type V2Flashcards = { kind: "flashcard"; items: { item_id: string; front: string; back: string; objective: string; difficulty: string }[] };
export type V2Mindmap = { kind: "mindmap"; nodes: { node_id: string; label: string; concept_id: string; evidence_ids?: string[] }[];
  edges: { source: string; target: string; label: string; evidence_ids?: string[] }[] };
export type V2McqItem = { item_id: string; question: string; difficulty: string;
  options: { option_id: string; text: string }[] };
export type V2PublicArtifact = { source_pages?: {page_from: number; page_to: number}[] } & (
  | { artifact_id: string; kind: "qa"; payload: {kind: "qa"; answer: string; abstained: boolean} }
  | { artifact_id: string; kind: "summary"; payload: V2Summary }
  | { artifact_id: string; kind: "flashcard"; payload: V2Flashcards }
  | { artifact_id: string; kind: "mindmap"; payload: V2Mindmap }
  | { artifact_id: string; kind: "mcq"; items: V2McqItem[] });
export type V2ArtifactResponse = { status: string; artifacts: V2PublicArtifact[];
  accepted: number; quality_gate?: "v2"; artifact_count?: number;
  requested?: number; missing?: number; abstained?: boolean;
  quality?: {needs_review_candidates: number; rejected_candidates: number;
    reasons: {code: string; message: string}[]} };
export type V2QuizResult = { job_id: string; document_id: string;
  total_questions: number; correct_count: number; score_percent: number;
  mode: "v2_preview" | "v2"; bkt_updated: boolean; parameter_version?: string;
  answers: { item_id: string; selected_option_id: string; correct_option_id: string;
    is_correct: boolean; explanation: string; concept_id?: string; mastery_next?: number; mastery_category?: string }[] };

export type AIUsageTotals = {
  cache_hits?: number;
  calls: number; generation_calls: number; count_token_calls: number; failed_calls: number;
  provider_retry_calls: number; input_tokens_known: number; output_tokens_known: number;
  thinking_tokens_known: number; cached_input_tokens_known: number;
  usage_complete_calls: number; usage_incomplete_calls: number;
  latency_p50_ms: number | null; latency_p95_ms: number | null;
  priced_calls: number; cost_unmeasured_calls: number;
  known_estimated_cost_usd: string | null; estimated_total_cost_usd: string | null;
};
export type AIUsageReport = {
  window_days: number; generated_at: string;
  usage: { totals: AIUsageTotals;
    by_model: (AIUsageTotals & {model: string; price_effective_date: string | null})[];
    error_counts: Record<string, number>; task_counts: Record<string, number>;
    task_type_counts?: Record<string, number>; cache_hit_counts?: Record<string, number>;
    cost_basis: string; usage_basis: string; limitations: string[] };
  quality: {total_jobs: number; status_counts: Record<string, number>;
    accepted_items_in_persisted_runs: number; requested_items_in_persisted_runs: number;
    missing_items_in_persisted_runs: number; gold_accuracy: null; gold_recall: null;
    production_release_approved: false};
};
export type CommunitySummary = { id: string; title: string; created_at: string; is_owner: boolean; flashcard_count: number; quiz_count: number;
  verified_notes: number; study_count: number; votes: number; voted: boolean; studied: boolean };
export type CommunityDetail = CommunitySummary & { flashcards: { id: string; front: string; back: string; topic: string; notes: string[] }[];
  questions: { id: string; question_text: string; topic: string; options: { option_id: string; text: string }[] }[] };
export type CommunityOptions = { publication: CommunitySummary | null; stale: boolean; eligible: { id: string; artifact_type: string; topic: string }[] };
export type CommunityGrade = { score_percent: number; answers: { id: string; is_correct: boolean; correct_option_id: string; explanation: string }[] };


export type DocumentMindmapOverview = {
  document_id:string; title:string; page_count:number; kind:"document_outline";
  status:"ready"|"outline_only"|"insufficient_data"; message:string;
  nodes:{id:string;label:string;kind:string;page:number|null;chunk_id:string|null}[];
  edges:{source:string;target:string;kind:"contains"}[];
  knowledge_map:{payload:MindmapPayload;artifact_id?:string;source_page?:number;source:string}|null;
};
export type AdminReviewContext = {
  review:ContentReviewRecord; target_revision:string; document_id:string; artifact_type:string;
  can_moderate:boolean; payload:Record<string,unknown>|null;
  sources:{quote:string;page_from:number;page_to:number;evidence_id:string}[];
};
