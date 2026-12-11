import type { AIUsageTotals } from "@/lib/types";

export function cacheHitRate(totals?: Pick<AIUsageTotals, "cache_hits" | "generation_calls"> | null): number | null {
  if (!totals || !Number.isFinite(totals.cache_hits) || !Number.isFinite(totals.generation_calls) || totals.cache_hits! < 0 || totals.generation_calls < 0) return null;
  const total = totals.cache_hits! + totals.generation_calls;
  return total ? totals.cache_hits! / total : null;
}
export function TokenSavings({ totals }: { totals?: AIUsageTotals | null }) {
  const rate = cacheHitRate(totals);
  return <aside className="edm-token-savings" aria-label="Hiệu quả tái sử dụng AI" title="Tỷ lệ sự kiện cache / (cache + lượt gọi generation, gồm retry). Không phải tỷ lệ trên từng yêu cầu người dùng."><span aria-hidden="true">✦</span><div><p className="text-xs font-semibold text-primary">{rate === null ? "Cache · Chưa có số liệu" : `Cache hit ${(rate * 100).toLocaleString("vi-VN",{maximumFractionDigits:1})}% sự kiện · ${totals!.cache_hits} lượt tái sử dụng`}</p><p className="mt-1 text-xs text-muted">Token tiết kiệm: chưa đo{totals ? ` · Provider ghi nhận ${totals.cached_input_tokens_known.toLocaleString("vi-VN")} cached input token (chỉ số riêng).` : " theo tài liệu/job này."}</p></div></aside>;
}
