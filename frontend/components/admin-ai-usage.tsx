"use client";
import { TokenSavings } from "@/components/token-savings";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import type { AIUsageReport } from "@/lib/types";
import { SelectField } from "@/components/select-field";

const number = (value: number) => value.toLocaleString("vi-VN");
const duration = (value: number | null) => value === null ? "Chưa đo" : `${(value / 1000).toFixed(2)} giây`;
const money = (value: string | null) => value === null ? "Chưa đo"
  : Number(value) > 0 && Number(value) < .000001 ? "<$0.000001" : `$${Number(value).toFixed(6)}`;

export function AdminAIUsage() {
  const { token, signOut } = useAuth();
  const [days, setDays] = useState(7);
  const [report, setReport] = useState<AIUsageReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    if (!token) return;
    setBusy(true); setError("");
    try { setReport(await api.adminAiUsage(token, days)); }
    catch (err) {
      if (err instanceof ApiError && err.status === 401) signOut();
      else setError(err instanceof Error ? err.message : "Không tải được báo cáo AI.");
    } finally { setBusy(false); }
  }, [token, days, signOut]);
  useEffect(() => { setReport(null); void refresh(); }, [refresh]);
  const totals = report?.usage.totals;
  return <section className="space-y-5 border-t border-line pt-6" aria-label="Theo dõi chất lượng và sử dụng AI">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><h2 className="text-xl font-bold text-fg">Chất lượng và sử dụng AI</h2>
        <p className="mt-1 text-sm text-muted">Số liệu từ từng lượt gọi thực tế, bao gồm retry và lượt không tạo được học liệu.</p></div>
      <div className="flex w-full items-end gap-2 sm:w-auto">
        <div className="min-w-0 flex-1 sm:min-w-44"><label htmlFor="usage-period" className="edm-filter-label">Khoảng thời gian</label>
          <SelectField id="usage-period" label="Khoảng thời gian báo cáo" value={String(days)}
            onChange={value => setDays(Number(value))} disabled={busy}
            options={[1,7,30,90].map(value=>({value:String(value),label:`${value} ngày gần đây`}))}/>
        </div>
        <button className="btn-secondary" type="button" disabled={busy} onClick={() => void refresh()}>{busy ? "Đang tải…" : "Làm mới"}</button>
      </div>
    </div>
    {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    {!totals ? <p role="status" className="text-sm text-muted">{busy ? "Đang đọc số liệu…" : "Chưa có báo cáo."}</p> : <>
      <TokenSavings totals={totals}/>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[["Lượt gọi tạo nội dung", number(totals.generation_calls)],
          ["Lượt gọi thất bại", number(totals.failed_calls)],
          ["Tái sử dụng học liệu (cache)", totals.cache_hits === undefined ? "—" : number(totals.cache_hits)],
          ["Độ trễ mỗi lượt gọi P95", duration(totals.latency_p95_ms)],
          ["Chi phí ước tính toàn bộ", money(totals.estimated_total_cost_usd)]].map(([label, value]) =>
            <div key={label} className="rounded-2xl border border-line bg-surface-2 p-4"><p className="text-sm text-muted">{label}</p><p className="mt-2 text-2xl font-bold text-fg">{value}</p></div>)}
      </div>
      {totals.calls === 0 && <p className="soft-note">Chưa ghi nhận lượt gọi trong khoảng thời gian này. Dữ liệu trước khi bật sổ sử dụng AI không được tự suy đoán.</p>}
      <p className="text-sm leading-7 text-muted">Token đã ghi nhận: đầu vào {number(totals.input_tokens_known)}, đầu ra {number(totals.output_tokens_known)}, suy luận {number(totals.thinking_tokens_known)}.
        {" "}Có {number(totals.usage_incomplete_calls)} lượt chưa có đủ usage; {number(totals.count_token_calls)} lượt đếm token được thống kê riêng.</p>
      {totals.cost_unmeasured_calls > 0 && <p className="soft-note">{number(totals.cost_unmeasured_calls)} lượt chưa tính được chi phí do thiếu usage hoặc đơn giá model.
        {" "}Phần ước tính đã đo: {money(totals.known_estimated_cost_usd)}. Đơn giá do quản trị viên cấu hình; đây không phải hóa đơn.</p>}
      <div className="overflow-x-auto rounded-xl border border-line"><table className="w-full text-left text-sm">
        <caption className="sr-only">Sử dụng AI theo model</caption>
        <thead className="bg-surface-2 text-muted"><tr>{["Model", "Tạo nội dung", "Thất bại", "P95 mỗi lượt", "Đã ước tính (USD)"].map(label => <th key={label} scope="col" className="whitespace-nowrap p-3">{label}</th>)}</tr></thead>
        <tbody>{report!.usage.by_model.map(row => <tr key={row.model} className="border-t border-line">
          <th scope="row" className="p-3 font-medium">{row.model}</th><td className="p-3">{number(row.generation_calls)}</td>
          <td className="p-3">{number(row.failed_calls)}</td><td className="p-3 whitespace-nowrap">{duration(row.latency_p95_ms)}</td>
          <td className="p-3">{money(row.known_estimated_cost_usd)}{row.price_effective_date && <span className="block text-xs text-muted">Đơn giá từ {row.price_effective_date}</span>}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="soft-note space-y-2 text-sm">
        <p>Học liệu v2 đã lưu: {number(report!.quality.accepted_items_in_persisted_runs)}/{number(report!.quality.requested_items_in_persisted_runs)} mục được chấp nhận; còn thiếu {number(report!.quality.missing_items_in_persisted_runs)} mục.</p>
        <p>Độ đúng trên bộ chuẩn người chấm: chưa đo. Điểm Quality Gate không thay thế đánh giá độc lập trên bộ chuẩn.</p>
        <p>P95 ở đây đo từng lượt gọi provider; chưa phải P95 toàn bộ tác vụ hay kết quả kiểm thử tải.</p>
      </div>
      {Object.keys(report!.usage.error_counts).length > 0 && <div className="flex flex-wrap gap-2" aria-label="Mã lỗi AI đã ghi nhận">
        {Object.entries(report!.usage.error_counts).map(([code, count]) => <span key={code} className="rounded-lg border border-line px-3 py-2 text-xs">{code}: {number(count)}</span>)}
      </div>}
      {report!.usage.task_type_counts && <div className="flex flex-wrap gap-2 text-xs" aria-label="Lượt gọi theo loại tác vụ">
        {Object.entries(report!.usage.task_type_counts).map(([task, count]) => <span key={task} className="rounded-lg border border-line px-3 py-2">{({extraction:"Trích xuất",topic_suggestions:"Gợi ý chủ đề",mcq:"Quiz",flashcard:"Flashcard",summary:"Tóm tắt",mindmap:"Mindmap",critic:"Kiểm định",revision:"Hiệu chỉnh",qa:"Hỏi đáp",edumind_cited_qa:"Hỏi đáp"} as Record<string,string>)[task] ?? "Tác vụ khác"}: {number(count)}</span>)}
      </div>}
    </>}
  </section>;
}
