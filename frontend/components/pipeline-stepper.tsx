import type { DocumentQualityReport, V2Job } from "@/lib/types";
import { DATA_STEPS, pipelineStates } from "@/lib/data-quality";

/** Stage-based, never estimates a timer or invents quality completion. */
export function PipelineStepper({ job, report }: { job?: V2Job | null; report?: DocumentQualityReport | null }) {
  // job.stage is a snapshot: elapsed time never implies completed processing.
  const states = pipelineStates(report, job, job?.stage);
  const labels: Record<string,string> = {done:"Đã thực hiện",running:"Đang xử lý",pending:"Chưa ghi nhận",partial:"Chưa đầy đủ",failed:"Bị gián đoạn"};
  return <ol className="edm-pipeline-steps edm-data-pipeline" aria-label="Các bước xử lý tài liệu">
    {DATA_STEPS.map((step, index) => <li key={step.id} data-state={states[step.id]}
      aria-current={states[step.id] === "running" ? "step" : undefined}>
      <span className="edm-step-dot" aria-hidden="true">{states[step.id] === "done" ? "✓" : index + 1}</span>
      <span><strong className="block text-xs font-semibold">{step.label}</strong><span className="text-[11px] text-muted">{labels[states[step.id]]}</span></span>
      {index < DATA_STEPS.length - 1 && <span aria-hidden="true" className="edm-data-connector"
        data-active={states[step.id] === "running" || states[DATA_STEPS[index + 1].id] === "running"}><svg className="edm-flow-beam edm-beam-horizontal" viewBox="0 0 100 8" preserveAspectRatio="none" focusable="false"><path d="M0 4H100"/><path className="edm-flow-beam-light" d="M0 4H100"/></svg><svg className="edm-flow-beam edm-beam-vertical" viewBox="0 0 8 100" preserveAspectRatio="none" focusable="false"><path d="M4 0V100"/><path className="edm-flow-beam-light" d="M4 0V100"/></svg><i/><i/><i/></span>}
    </li>)}
  </ol>;
}

export function DataPreparationMetrics({report}: {report:DocumentQualityReport}) {
  const entries = [["Trang đã đọc",`${report.stored_pages}/${report.page_count ?? "—"}`],
    ["Đoạn nguồn",String(report.chunk_count)], ["KnowledgeUnit V2 đã lưu",String(report.knowledge_units)],
    ["Chunk hợp lệ / lỗi cấu trúc",`${report.valid_chunks} / ${report.invalid_chunks}`],
    ["Lượt kiểm định đạt / bị loại",`${report.quality.accepted} / ${report.quality.rejected}`],
    ["Chờ kiểm định thêm",String(report.quality.needs_review)]];
  return <div className="space-y-3"><dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
    {entries.map(([label,value]) => <div key={label} className="rounded-xl border border-line bg-surface-2 p-3"><dt className="text-xs text-muted">{label}</dt><dd className="mt-1 text-lg font-bold tabular-nums">{value}</dd></div>)}
  </dl><p className="text-xs leading-6 text-muted">Hợp lệ về cấu trúc chunk khác với vượt Quality Gate học liệu. Hoàn thành bước kiểm định không đồng nghĩa mọi học liệu đều đạt.</p></div>;
}
