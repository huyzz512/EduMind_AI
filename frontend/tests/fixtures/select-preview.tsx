"use client";
// Synthetic browser-check fixture. The check script mounts it temporarily in app/.
import { useEffect, useRef, useState } from "react";
import { SelectField } from "@/components/select-field";
import { TopicPicker } from "@/components/topic-picker";
import { useDismissibleLayer } from "@/lib/use-dismissible-layer";

export default function UiReviewPreview() {
  const [hydrated,setHydrated]=useState(false);
  useEffect(()=>setHydrated(true),[]);
  const [value,setValue]=useState("summary"),[topic,setTopic]=useState("");
  const [open,setOpen]=useState(false);
  const box=useRef<HTMLDivElement>(null),button=useRef<HTMLButtonElement>(null);
  useDismissibleLayer(open,()=>setOpen(false),box,button);
  const options=[{value:"summary",label:"Tóm tắt",description:"Những ý chính trong tài liệu"},
    {value:"flashcard",label:"Flashcard"},{value:"mindmap",label:"Sơ đồ tư duy"},
    {value:"disabled",label:"Không khả dụng",disabled:true},{value:"qa",label:"Đặt câu hỏi có trích dẫn nguồn"},
    {value:"long",label:"CHƯƠNG 4: HỌC MÁY VÀ CÁC PHƯƠNG PHÁP PHÂN LOẠI DỮ LIỆU – NỘI DUNG DÀI ĐỂ KIỂM TRA XUỐNG DÒNG"}];
  return <div className="space-y-5" data-ui-ready={hydrated}>
    <div className="panel"><h1 className="section-title">Kiểm tra giao diện · Dữ liệu tổng hợp</h1>
      <p className="text-muted">Trang tạm để kiểm tra các điều khiển, không gọi AI.</p>
      <button id="theme-preview" className="btn-secondary mt-3" onClick={()=>document.documentElement.classList.toggle("dark")}>Đổi giao diện</button>
    </div>
    <section className="panel grid gap-4 sm:grid-cols-2">
      <div><label className="edm-filter-label" htmlFor="preview-select">Loại học liệu</label>
        <SelectField id="preview-select" label="Loại học liệu" value={value} options={options} onChange={setValue}/>
        <output id="preview-value" className="mt-2 block text-sm text-muted">{value}</output>
      </div>
      <div><label className="edm-filter-label" htmlFor="preview-topic">Chủ đề trong PDF</label>
        <TopicPicker id="preview-topic" value={topic} onChange={setTopic} placeholder="Chọn chủ đề" options={options.map(o=>o.label)}/>
      </div>
      <SelectField id="preview-disabled" label="Ô bị khóa" value="summary" options={options} disabled onChange={()=>{}}/>
      <SelectField id="preview-empty" label="Ô rỗng" value="" options={[]} placeholder="Chưa có công việc" onChange={()=>{}}/>
      <div ref={box} className="relative"><button ref={button} id="preview-layer" className="btn-secondary" onClick={()=>setOpen(v=>!v)}>Mở thông báo mẫu</button>
        {open&&<div id="preview-layer-panel" className="edm-overlay-panel absolute top-full z-50 mt-2 p-4"><a href="#preview-bottom" className="text-primary">Xem hoạt động mẫu</a></div>}
      </div>
    </section>
    <section className="panel h-24 overflow-hidden"><label className="edm-filter-label" htmlFor="preview-clipped">Menu trong thẻ giới hạn chiều cao</label>
      <SelectField id="preview-clipped" label="Menu trong thẻ" value={value} options={options} onChange={setValue}/>
    </section>
    <div className="h-80"/>
    <section id="preview-bottom" className="panel"><label className="edm-filter-label" htmlFor="preview-bottom-select">Menu gần đáy màn hình</label>
      <SelectField id="preview-bottom-select" label="Menu đáy màn hình" value={value} options={options} onChange={setValue}/>
    </section>
    <button id="preview-after" className="btn-secondary">Sau menu</button>
  </div>;
}
