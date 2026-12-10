"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { pageQualityDisplay, qualityWarningLabel } from "@/lib/data-quality";
import type { DocumentQualityReport } from "@/lib/types";

const tones: Record<string,string> = {success:"bg-success-soft text-success border-success/30",warning:"bg-warning-soft text-warning border-warning/30",
  danger:"bg-danger-soft text-danger border-danger/30",unknown:"bg-surface-2 text-muted border-line"};
const names: Record<string,string> = {success:"Tốt",warning:"Trung bình / cần đối chiếu",danger:"Cần kiểm tra lại",unknown:"Chưa đo"};

export function PageQualityHeatmap({documentId,report}: {documentId:string;report:DocumentQualityReport}) {
  const [selected,setSelected] = useState<number|null>(null), [windowIndex,setWindowIndex] = useState(0);
  useEffect(()=>{setSelected(null);setWindowIndex(0);},[documentId]);
  const pages = useMemo(()=>new Map(report.pages.map(page=>[page.page_number,page])),[report]);
  const total = Math.min(5000, Math.max(report.page_count ?? 0, ...report.pages.map(page=>page.page_number),0));
  const size = 48, start = Math.min(windowIndex,Math.max(0,Math.ceil(total/size)-1))*size;
  const visible = Array.from({length:Math.min(size,total-start)},(_,index)=>start+index+1);
  const active = selected ? pages.get(selected) : undefined;
  const view = pageQualityDisplay(active);
  return <section className="space-y-4" aria-label="Bản đồ nhiệt chất lượng từng trang">
    <div><h3 className="font-bold">Page Quality Heatmap</h3><p className="mt-1 text-xs leading-6 text-muted">Xanh: chỉ số ≥80%; vàng: cần đối chiếu; đỏ: thiếu chữ, lỗi ký tự hoặc chỉ số thấp; xám: chưa đo. Cảnh báo lỗi được ưu tiên hơn màu theo điểm.</p></div>
    <p className="soft-note text-xs">Khi parser chưa cung cấp độ tin cậy, phần trăm hiển thị là tỷ lệ ký tự không có dấu hiệu lỗi font. Chỉ số này không đo độ đúng OCR, kiến thức hay công thức.</p>
    {!total ? <p className="text-sm text-muted">Chưa có số trang hoặc dữ liệu trích xuất để vẽ bản đồ.</p> : <>
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-6 lg:grid-cols-8">
        {visible.map(number=>{const page=pages.get(number),display=pageQualityDisplay(page);
          return <button key={number} type="button" aria-pressed={selected===number} onClick={()=>setSelected(number)}
            aria-label={`Trang ${number}: ${names[display.tone]}, ${display.basis}${display.score===null ? "" : ` ${Math.round(display.score*100)}%`}`}
            className={`edm-page-quality rounded-xl border p-3 text-left transition ${tones[display.tone]} ${selected===number ? "ring-2 ring-primary ring-offset-2 ring-offset-surface" : ""}`}>
            <strong className="block text-sm">Trang {number}</strong><span className="mt-1 block text-xs tabular-nums">{display.score===null ? "Chưa đo" : `${Math.round(display.score*100)}%`}</span>
          </button>;})}
      </div>
      {total>size && <nav aria-label="Phân trang heatmap" className="flex flex-wrap items-center justify-between gap-2"><button type="button" className="btn-secondary text-xs" disabled={!start} onClick={()=>setWindowIndex(index=>index-1)}>Nhóm trước</button><span className="text-xs text-muted">Trang {start+1}–{start+visible.length}/{total}</span><button type="button" className="btn-secondary text-xs" disabled={start+size>=total} onClick={()=>setWindowIndex(index=>index+1)}>Nhóm tiếp</button></nav>}
    </>}
    {selected!==null && <div key={selected} className="edm-enter space-y-3 rounded-2xl border border-line bg-surface-2 p-4" role="region" aria-label={`Chi tiết chất lượng trang ${selected}`}>
      <h4 className="font-semibold">Trang {selected} · {names[view.tone]}</h4>
      <p className="text-sm">{view.basis}: {view.score===null ? "Chưa có dữ liệu" : `${Math.round(view.score*100)}%`}</p>
      {active ? <><p className="text-xs text-muted">{active.character_count} ký tự không phải khoảng trắng · {active.broken_character_count} ký tự có dấu hiệu lỗi font.</p>
        {active.warnings.length ? <ul className="list-disc space-y-1 pl-5 text-sm">{active.warnings.map(code=><li key={code}>{qualityWarningLabel(code)}</li>)}</ul> : <p className="text-xs text-muted">Pipeline chưa ghi nhận cảnh báo cho trang này. Vẫn cần đối chiếu công thức với bản gốc.</p>}</> : <p className="text-sm text-muted">Trang chưa có bản trích xuất hoặc kết quả đo đã lưu.</p>}
      <Link className="btn-secondary text-xs" href={`/documents/${encodeURIComponent(documentId)}?page=${selected}`}>Mở trang {selected} trong Reader</Link>
    </div>}
  </section>;
}
