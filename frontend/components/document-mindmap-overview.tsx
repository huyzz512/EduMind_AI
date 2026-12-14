"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Background, Controls, MiniMap, ReactFlow, Position } from "@xyflow/react";
import type { Node, Edge } from "@xyflow/react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth-provider";
import { LoadingSkeleton } from "@/components/motion-primitives";
import { LearningMindmap } from "@/components/learning-mindmap";
import { DocumentLearning } from "@/components/document-learning";
import { outlineBranch } from "@/lib/mindmap-branches";
import { layoutGraph } from "@/lib/graph-layout";
import type { DocumentMindmapOverview } from "@/lib/types";

export function DocumentMindmap({documentId,hasChunks}:{documentId:string;hasChunks:boolean}) {
  const {token}=useAuth();const [data,setData]=useState<DocumentMindmapOverview|null>(null);
  const [error,setError]=useState("");const [attempt,setAttempt]=useState(0);const [vertical,setVertical]=useState(true);
  const [expandedGroup,setExpandedGroup]=useState<string|null>(null);
  const [branchPage,setBranchPage]=useState(0);
  useEffect(()=>{setExpandedGroup(null);setBranchPage(0);},[documentId,attempt]);
  const branch=useMemo(()=>outlineBranch(data?.nodes??[],expandedGroup,branchPage),[data,expandedGroup,branchPage]);
  useEffect(()=>{
    if(!token)return;const controller=new AbortController();setData(null);setError("");
    void api.documentMindmapOverview(token,documentId,controller.signal).then(value=>{if(!controller.signal.aborted)setData(value);})
      .catch(error=>{if(!controller.signal.aborted)setError(error instanceof Error?error.message:"Chưa tải được sơ đồ tổng quan.");});
    return()=>controller.abort();
  },[token,documentId,attempt]);
  const graph=useMemo(()=>{
    if(!data)return{nodes:[],edges:[]};
    const positions=layoutGraph(branch.nodes.map(node=>({id:node.id,width:240,height:120})),branch.edges,vertical?"TB":"LR");
    const nodes:Node[]=branch.nodes.map(node=>({id:node.id,position:positions[node.id],sourcePosition:vertical?Position.Bottom:Position.Right,targetPosition:vertical?Position.Top:Position.Left,
      data:{label:<div className="space-y-2 text-left"><strong title={node.label} className="block line-clamp-3 break-words text-sm leading-6">{node.label}</strong>{node.kind==="group"&&<button type="button" className="nodrag nopan block w-full rounded-lg border border-primary/30 px-2 py-1 text-xs font-semibold text-primary" aria-expanded={expandedGroup===node.id} onClick={()=>{setExpandedGroup(value=>value===node.id?null:node.id);setBranchPage(0);}}>{expandedGroup===node.id?"Thu nhánh":"Mở nhánh"} · {branch.groups.find(group=>group.id===node.id)?.members.length} đề mục</button>}{node.page&&<Link className="nodrag nopan inline-flex text-xs font-semibold text-primary underline" href={`/documents/${encodeURIComponent(documentId)}?page=${node.page}`}>Mở trang {node.page}</Link>}</div>},
      style:{width:240,padding:14,borderRadius:14,background:"rgb(var(--surface))",border:"1px solid rgb(var(--border))",color:"rgb(var(--text))",fontSize:13,lineHeight:1.6},ariaLabel:node.label}));
    const edges:Edge[]=branch.edges.map((edge,index)=>({id:`outline-${index}`,source:edge.source,target:edge.target,type:"default",style:{stroke:"rgb(var(--mindmap-edge))",strokeWidth:1.2,opacity:.6}}));
    return {nodes,edges};
  },[data,documentId,vertical,branch,expandedGroup]);
  return <section className="panel space-y-4" aria-label="Sơ đồ tổng quan tài liệu">
    <div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><p className="section-eyebrow">Toàn cảnh tài liệu</p><h2 className="section-title mt-1">Sơ đồ tổng quan</h2><p className="mt-1 text-sm leading-6 text-muted">Mở ngay từ dữ liệu đã có, không tự gọi AI hoặc phát sinh phí.</p></div><button type="button" className="btn-secondary" onClick={()=>setAttempt(v=>v+1)}>Làm mới sơ đồ</button></div>
    {error?<div role="alert" className="soft-note text-danger">{error}<button type="button" className="ml-2 underline" onClick={()=>setAttempt(v=>v+1)}>Thử lại</button></div>:!data?<LoadingSkeleton label="Đang đọc cấu trúc tài liệu..."/>:<>
      <p role="status" className="soft-note">{data.message}</p>
      {data.knowledge_map?<LearningMindmap documentId={documentId} artifactId={data.knowledge_map.artifact_id} sourcePage={data.knowledge_map.source_page} content={data.knowledge_map.payload}/>:data.status!=="insufficient_data"&&<>
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold">Bố cục từ đề mục và trang PDF</h3><button type="button" className="btn-quiet text-xs" onClick={()=>setVertical(value=>!value)}>{vertical?"Xếp ngang":"Xếp dọc"}</button></div>
        {branch.groups.length>0&&<div className="soft-note space-y-2" data-outline-grouping="true"><p>{branch.total} đề mục được gom thành {branch.groups.length} nhánh bố cục. Chọn “Mở nhánh” để xem tối đa 6 mục mỗi lượt.</p>{branch.group&&<div className="flex flex-wrap items-center gap-2"><strong>{branch.group.label}</strong><button type="button" className="btn-quiet text-xs" disabled={branch.page===0} onClick={()=>setBranchPage(value=>value-1)}>Mục trước</button><span className="text-xs">{branch.page+1}/{branch.pages}</span><button type="button" className="btn-quiet text-xs" disabled={branch.page+1>=branch.pages} onClick={()=>setBranchPage(value=>value+1)}>Mục tiếp</button></div>}</div>}
        <div className="edm-mindmap h-[450px] overflow-hidden rounded-xl border border-line" data-outline-graph="true">
          <ReactFlow key={`${vertical}:${expandedGroup}:${branch.page}`} nodes={graph.nodes} edges={graph.edges} fitView fitViewOptions={{padding:.12,minZoom:.15,maxZoom:1}} minZoom={.15} nodesConnectable={false} nodesDraggable={false} aria-label="Sơ đồ bố cục tài liệu">
            <Background color="rgb(var(--mindmap-grid))"/><Controls showInteractive={false}/><MiniMap style={{width:100,height:70,background:"rgb(var(--surface-2))"}} nodeColor="rgb(var(--primary))" pannable zoomable/>
          </ReactFlow>
        </div><details open className="rounded-xl border border-line p-3"><summary className="cursor-pointer text-sm font-semibold">Danh sách đề mục dễ đọc</summary><ul className="mt-3 space-y-2">{data.nodes.filter(node=>node.id!=="document").map(node=><li key={node.id} className="break-words text-sm leading-6">{node.page?<Link className="text-primary underline" href={`/documents/${encodeURIComponent(documentId)}?page=${node.page}`}>{node.label} · Trang {node.page}</Link>:node.label}</li>)}</ul></details><p className="text-xs leading-6 text-muted">Kéo nền hoặc dùng nút +/− để đọc từng nhánh. Đường nối “Bao gồm” chỉ biểu diễn bố cục tài liệu. Chưa có đủ dữ liệu để xác nhận quan hệ kiến thức hoặc gắn mức BKT cho những nhánh này.</p>
      </>}
    </>}
    <details className="rounded-xl border border-line p-3"><summary className="cursor-pointer text-sm font-semibold text-primary">Tạo thêm sơ đồ kiến thức bằng AI</summary><div className="mt-3"><DocumentLearning documentId={documentId} hasChunks={hasChunks} fixedKind="mindmap"/></div></details>
  </section>;
}
