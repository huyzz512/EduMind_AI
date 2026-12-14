import type { LearningArtifact } from "@/lib/types";

export const QUIZ_NO_GROWTH_LIMIT = 3;
export const QUIZ_MAX_ATTEMPTS = 60;
type Candidate = Pick<LearningArtifact, "status" | "rejection_reasons" | "warnings">;
export type QuizBatchProgress = { attempt: number; limit: number; available: number; target: number };
type Options = {
  available: number; target: number;
  generate: (attempt: number) => Promise<Candidate | { status: "no_source" }>;
  readAvailable: () => Promise<number>;
  shouldStop: () => boolean;
  onProgress: (progress: QuizBatchProgress) => void;
};

/** Count new usable server questions, not requests or model-assigned acceptance. */
export async function fillQuizPool(options: Options) {
  let available = options.available, attempts = 0, noGrowth = 0;
  const missing = Math.max(0, options.target - available);
  const limit = missing ? Math.min(QUIZ_MAX_ATTEMPTS, Math.max(8, missing * 4)) : 0;
  const counts = { added: 0, needsReview: 0, rejected: 0, repeated: 0, sourcesSkipped: 0 };
  let reason: "complete" | "cancelled" | "no_growth" | "limit" | "error" = "limit";
  let error: unknown, lastRejectedArtifact: Candidate | undefined;
  while (attempts < limit && available < options.target) {
    if (options.shouldStop()) { reason = "cancelled"; break; }
    options.onProgress({ attempt: attempts + 1, limit, available, target: options.target });
    try {
      const artifact = await options.generate(attempts++);
      if (artifact.status === "no_source") counts.sourcesSkipped++;
      else if (artifact.status !== "accepted") lastRejectedArtifact = artifact;
      if (artifact.status === "needs_review") counts.needsReview++;
      if (artifact.status === "rejected") counts.rejected++;
      const updated = await options.readAvailable();
      if (updated > available) { counts.added += updated - available; noGrowth = 0; }
      else { noGrowth++; if (artifact.status === "accepted") counts.repeated++; }
      available = updated;
      options.onProgress({ attempt: attempts, limit, available, target: options.target });
      if (available >= options.target) { reason = "complete"; break; }
      if (options.shouldStop()) { reason = "cancelled"; break; }
      if (noGrowth >= QUIZ_NO_GROWTH_LIMIT) { reason = "no_growth"; break; }
    } catch (caught) { error = caught; reason = "error"; break; }
  }
  if (available >= options.target) reason = "complete";
  return { available, attempts, limit, reason, counts, error, lastRejectedArtifact };
}
