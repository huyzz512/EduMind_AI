import type { V2Job } from "@/lib/types";

/** Stage-based, never estimates a timer or invents quality completion. */
export function PipelineStepper({ job }: { job: V2Job }) {
  const stages = job.job_type === "document_preflight"
    ? [{ label: "Đọc tài liệu", stages: ["pending", "document_integrity"] }, { label: "Kiểm tra PDF", stages: [] }]
    : job.job_type === "knowledge_prepare"
      ? [{ label: "Đọc nguồn", stages: ["pending", "document_integrity"] }, { label: "Trích xuất tri thức", stages: ["knowledge_preparation", "waiting_for_preparation"] }]
      : [{ label: "Đọc nguồn", stages: ["pending", "document_integrity", "loading_sources"] },
        { label: job.stage === "hybrid_retrieval" ? "Tìm nguồn liên quan" : "Trích xuất tri thức", stages: ["knowledge_preparation", "waiting_for_preparation", "hybrid_retrieval"] },
        { label: "Tạo & kiểm định", stages: ["generation_and_quality"] }];
  const complete = job.status === "completed";
  const active = stages.findIndex(step => step.stages.includes(job.stage ?? "pending"));
  const current = active < 0 ? 0 : active;
  return <ol className="edm-pipeline-steps" aria-label="Các bước xử lý tài liệu">
    {stages.map((step, index) => <li key={step.label} data-state={complete ? "done" : active >= 0 && index < current ? "done" : index === current ? job.status : "pending"}
      aria-current={!complete && index === current ? "step" : undefined}>
      <span className="edm-step-dot" aria-hidden="true">{complete || active >= 0 && index < current ? "✓" : index + 1}</span><span>{step.label}</span>
    </li>)}
  </ol>;
}
