"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Background, MarkerType, MiniMap, Panel, ReactFlow, Position } from "@xyflow/react";
import type { Edge, Node, NodeChange, ReactFlowInstance } from "@xyflow/react";
import { collapsedBranchNodes, mapConceptMastery, masteryDisplayBand, nodeMatchesSearch, prepareMindmap } from "@/lib/mindmap-display";
import { MasteryBar, useReducedMotion } from "@/components/motion-primitives";
import { useStudy } from "@/components/study-provider";
import { EvidenceButton } from "@/components/evidence-button";
import { knowledgeBranch } from "@/lib/mindmap-branches";
import { layoutGraph } from "@/lib/graph-layout";
import { studyLink } from "@/lib/reader-navigation";
import Link from "next/link";
import type { MindmapPayload } from "@/lib/types";

/** Never create artificial relationships. Layout prioritizes sourced connections. */
export function LearningMindmap({ content, documentId, artifactId, sourcePage }: { content: MindmapPayload; documentId?: string; artifactId?: string; sourcePage?: number }) {
  const study = useStudy();
  const docId = documentId ?? study.documentId;
  const [colorMode, setColorMode] = useState<"light"|"dark">("light");
  const [direction,setDirection]=useState<"LR"|"TB">("LR");
  const [visibleLimit,setVisibleLimit]=useState(60);
  const [showAll,setShowAll]=useState(false);
  const [branchPage,setBranchPage]=useState(0);
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const reduced = useReducedMotion();
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [settledHidden, setSettledHidden] = useState<Set<string>>(new Set());
  const [hovered, setHovered] = useState<string | null>(null);
  const [flow, setFlow] = useState<ReactFlowInstance | null>(null);
  const graphElement = useRef<HTMLDivElement>(null);
  const [measurements, setMeasurements] = useState<Record<string, { width: number; height: number }>>({});
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const onNodesChange = useCallback((changes: NodeChange[]) => {
    const moved = changes.filter(change => change.type === "position" && change.position);
    if (moved.length) setPositions(previous => {
      const next = { ...previous };
      for (const change of moved) if (change.type === "position" && change.position) next[change.id] = change.position;
      return next;
    });
    const dimensions = changes.filter(change => change.type === "dimensions" && change.dimensions);
    if (!dimensions.length) return;
    setMeasurements(previous => {
      let next = previous;
      for (const change of dimensions) {
        if (change.type !== "dimensions" || !change.dimensions) continue;
        const { width, height } = change.dimensions;
        if (previous[change.id]?.width === width && previous[change.id]?.height === height) continue;
        if (next === previous) next = { ...previous };
        next[change.id] = { width, height };
      }
      return next;
    });
  }, []);
  const graphId = useId();
  const sourceKey = content.nodes.map(node => node.node_id).join("\0");
  useEffect(() => { setPositions({}); setCollapsed(new Set()); setHovered(null); setSelectedId(null); setQuery(""); }, [sourceKey]);
  useEffect(() => {
    const update = () => setColorMode(document.documentElement.classList.contains("dark") ? "dark" : "light");
    update();
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, []);
  const { nodes: meaningful, edges: supported, omitted } = useMemo(() => prepareMindmap(content), [content]);
  const linked = useMemo(() => new Set(supported.flatMap(e => [e.source, e.target])), [supported]);
  const hasConnections = supported.length > 0;
  const heatmap = useMemo(() => new Map([...mapConceptMastery(meaningful, study.mastery)].map(([id, record]) =>
    [id, { ...record, category: masteryDisplayBand(record.value) }])), [meaningful, study.mastery]);
  const weakValues = [...heatmap.values()].filter(record => record.category === "weak").map(record => record.value);
  const lowest = weakValues.length ? Math.min(...weakValues) : null;
  const selected = meaningful.find(node => node.node_id === selectedId);

  const dense=meaningful.length>12||supported.length>16;
  const compact=dense&&!showAll;
  const focusedId=selectedId??(query?meaningful.find(node=>nodeMatchesSearch(node.label,query))?.node_id:null)??null;
  const focused=useMemo(()=>knowledgeBranch(meaningful,supported,focusedId,branchPage),[meaningful,supported,focusedId,branchPage]);
  useEffect(()=>{setBranchPage(0);setPositions({});},[focusedId,showAll,sourceKey]);
  useEffect(()=>{setShowAll(false);},[sourceKey]);
  const visibleNodes = useMemo(() => {
    if(compact)return focused.nodes;
    const ranked = [...meaningful].sort((a,b) => Number(nodeMatchesSearch(b.label, query)) - Number(nodeMatchesSearch(a.label, query)) || Number(linked.has(b.node_id)) - Number(linked.has(a.node_id)));
    return ranked.slice(0, visibleLimit);
  }, [meaningful, linked, query, visibleLimit, compact, focused]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map(n => n.node_id)), [visibleNodes]);
  const visibleEdges = useMemo(() => compact?focused.edges:supported.filter(e => visibleIds.has(e.source) && visibleIds.has(e.target)), [supported, visibleIds, compact, focused]);
  const hiddenIds = useMemo(() => collapsedBranchNodes(visibleEdges, collapsed), [visibleEdges, collapsed]);
  const branches = visibleNodes.filter(node => visibleEdges.some(edge => edge.source === node.node_id));
  useEffect(() => {
    if (!query.trim()) return;
    const timer = window.setTimeout(() => {
      const match = visibleNodes.find(node => nodeMatchesSearch(node.label, query));
      if (!match) return;
      const node = flow?.getNode(match.node_id);
      if (node) { void flow?.setCenter(node.position.x + 117, node.position.y + 70, { zoom: flow.getZoom(), duration: reduced ? 0 : 250 }); }
    }, 150);
    return () => window.clearTimeout(timer);
  }, [query, visibleNodes, flow, reduced]);
  useEffect(() => {
    if (!flow || !graphElement.current) return;
    let timer: ReturnType<typeof setTimeout>;
    const observer = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        const focusedId = selectedId ?? (query ? visibleNodes.find(node => nodeMatchesSearch(node.label, query))?.node_id : undefined);
        const node = focusedId ? flow.getNode(focusedId) : undefined;
        if (node) {
          const zoom = Math.min(flow.getZoom(), Math.max(.25, (graphElement.current!.clientWidth - 32) / 235));
          void flow.setCenter(node.position.x + 117, node.position.y + 70, { zoom, duration: reduced ? 0 : 250 });
        } else { void flow.fitView({ padding: .2, duration: reduced ? 0 : 250 }); }
      }, 150);
    });
    observer.observe(graphElement.current);
    return () => { observer.disconnect(); clearTimeout(timer); };
  }, [flow, query, selectedId, visibleNodes, reduced]);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettledHidden(hiddenIds), reduced ? 0 : 250);
    return () => window.clearTimeout(timer);
  }, [hiddenIds, reduced]);

  useEffect(()=>{const timer=window.setTimeout(()=>{void flow?.fitView({padding:.2,duration:reduced?0:250});},50);return()=>window.clearTimeout(timer);},[direction,visibleLimit,flow,reduced,compact,focusedId,focused.page]);

  const graph = useMemo((): { nodes: Node[]; edges: Edge[] } => {
    const automatic=layoutGraph(visibleNodes.map(node=>({id:node.node_id,width:measurements[node.node_id]?.width??235,height:measurements[node.node_id]?.height??150})),visibleEdges,direction);
    const modelNodes: Node[] = visibleNodes.map(node => {
      return {
        id: node.node_id,
        type: "default",
        initialWidth: 235, initialHeight: 150,
        measured: measurements[node.node_id],
        position: positions[node.node_id] ?? automatic[node.node_id],
        sourcePosition:direction==="LR"?Position.Right:Position.Bottom, targetPosition:direction==="LR"?Position.Left:Position.Top,
        data: { label: <div className="space-y-2 text-left">
          <div className="flex items-center gap-3"><svg viewBox="0 0 40 40" width="38" height="38" className="shrink-0" aria-hidden="true">
            <circle cx="20" cy="20" r="16" fill="none" stroke="rgb(var(--border))" strokeWidth="3"/>
            {heatmap.has(node.node_id) && <circle cx="20" cy="20" r="16" fill="none" stroke="currentColor" strokeWidth="3" pathLength="100" strokeDasharray={`${heatmap.get(node.node_id)!.percent} 100`} transform="rotate(-90 20 20)"/>}
            <text x="20" y="24" textAnchor="middle" fontSize="10" fill="currentColor">{heatmap.get(node.node_id)?.percent ?? "?"}</text>
          </svg><span>{node.label}</span></div>
          <span className="block text-[11px]">{heatmap.has(node.node_id) ? `${heatmap.get(node.node_id)!.percent}% · ${{ weak: "Cần ôn gấp", medium: "Đang tiến bộ", strong: "Thành thạo" }[heatmap.get(node.node_id)!.category]}` : study.masteryLoading ? "Đang tải BKT..." : "Chưa có BKT"}</span>
          {docId && <Link className="nodrag nopan block rounded-lg border border-current/30 px-2 py-1.5 text-center text-[11px]" href={studyLink(docId, "quiz", { conceptId: node.concept_id, topic: node.label })} onClick={event => event.stopPropagation()}>Luyện ngay chủ đề này</Link>}
        </div> },
        className: `edm-bkt-node ${heatmap.get(node.node_id)?.category === "weak" && heatmap.get(node.node_id)?.value === lowest ? "edm-bkt-weakest" : ""}`,
        ariaLabel: `${node.label} · ${heatmap.get(node.node_id)?.percent ?? "Chưa có"} BKT`,
        ariaRole: "group",
        hidden: hiddenIds.has(node.node_id) && settledHidden.has(node.node_id),
        focusable: !hiddenIds.has(node.node_id),
        domAttributes: { "aria-hidden": hiddenIds.has(node.node_id) },
        style: {
          opacity: hiddenIds.has(node.node_id) ? 0 : query && !nodeMatchesSearch(node.label, query) ? 0.25 : 1,
          pointerEvents: hiddenIds.has(node.node_id) ? "none" : "auto",
          padding: "14px 18px", width: 235, borderRadius: 16,
          fontSize: 13, lineHeight: 1.55, fontWeight: 600,
          whiteSpace: "normal", overflowWrap: "anywhere",
          border: `1px solid rgb(var(--${heatmap.get(node.node_id)?.category === "weak" ? "danger" : heatmap.get(node.node_id)?.category === "medium" ? "warning" : heatmap.get(node.node_id)?.category === "strong" ? "success" : "mindmap-node-border"}))`,
          background: `rgb(var(--${heatmap.get(node.node_id)?.category === "weak" ? "danger-soft" : heatmap.get(node.node_id)?.category === "medium" ? "warning-soft" : heatmap.get(node.node_id)?.category === "strong" ? "success-soft" : "mindmap-node"}))`,
          color: "rgb(var(--text))",
          boxShadow: "var(--shadow-panel)",
        },
      };
    });
    const modelEdges: Edge[] = visibleEdges.map((edge, i) => ({
      id: `${edge.source}-${edge.target}-${i}`,
      source: edge.source, target: edge.target,
      label: edge.label?.trim() || undefined,
      type: "default",
      animated: false,
      className: hovered === edge.source || hovered === edge.target || selectedId === edge.source || selectedId === edge.target ? "edm-energy-edge" : undefined,
      hidden: (hiddenIds.has(edge.source) || hiddenIds.has(edge.target)) && (settledHidden.has(edge.source) || settledHidden.has(edge.target)),
      style: { stroke: "rgb(var(--mindmap-edge))", strokeWidth: hovered === edge.source || hovered === edge.target ? 3.5 : 1.8,
        opacity: hiddenIds.has(edge.source) || hiddenIds.has(edge.target) ? 0 : hovered && hovered !== edge.source && hovered !== edge.target ? 0.3 : 1 },
      labelStyle: { fill: "rgb(var(--text))", fontSize: 12 },
      markerEnd: { type: MarkerType.ArrowClosed, color: "rgb(var(--mindmap-edge))" },
    }));
    return { nodes: modelNodes, edges: modelEdges };
  }, [visibleNodes, visibleEdges, hiddenIds, settledHidden, hovered, heatmap, lowest, docId, query, study.masteryLoading, measurements, positions, selectedId, direction]);

  if (!meaningful.length) {
    return <div className="rounded-2xl border border-dashed border-line bg-surface-2 px-5 py-8 text-center text-sm leading-7 text-muted">
      Chưa trích xuất được khái niệm đủ rõ để trình bày thành sơ đồ. Hãy thử chủ đề cụ thể hơn.
    </div>;
  }

  return <div className="space-y-3">
    <label className="input-label" htmlFor={`${graphId}-search`}>Tìm nhanh node kiến thức</label>
    <input id={`${graphId}-search`} className="input-field" value={query} onChange={event => { setQuery(event.target.value); setSelectedId(null); setCollapsed(new Set()); }} placeholder="Tìm theo tên khái niệm..." maxLength={150}/>
    {query && <p role="status" className="text-xs text-muted">{meaningful.filter(node => nodeMatchesSearch(node.label, query)).length} khái niệm khớp. {compact?"Chọn kết quả trong danh sách để chuyển nhánh.":"Các node khác được làm mờ để giữ cấu trúc nguồn."}</p>}
      <p className="text-xs text-muted">Màu hiển thị: Đỏ &lt;50% · Vàng 50–79% · Xanh ngọc ≥80%. Dấu ? là chưa có BKT. Kéo node để sắp xếp; kéo nền để di chuyển. Chỉ phân nhóm màu trên giao diện, không đổi chính sách BKT.</p>
    {study.masteryError && <p role="alert" className="soft-note">Chưa tải được BKT. <button type="button" className="font-semibold underline" onClick={() => void study.refreshMastery()}>Thử tải lại BKT</button></p>}
    {dense&&<div className="soft-note space-y-2" data-knowledge-branches="true"><p>{compact?"Đang tập trung một khái niệm và tối đa 6 đường liên kết có nguồn. Tìm kiếm hoặc chọn khái niệm khác để chuyển nhánh.":"Đang xem toàn bộ liên kết của các node được tải."}</p><div className="flex flex-wrap items-center gap-2"><button type="button" className="btn-secondary text-xs" onClick={()=>setShowAll(value=>!value)}>{showAll?"Thu gọn theo nhánh":"Xem toàn bộ liên kết"}</button>{compact&&<><button type="button" className="btn-quiet text-xs" disabled={focused.page===0} onClick={()=>setBranchPage(value=>value-1)}>Liên kết trước</button><span className="text-xs">{focused.page+1}/{focused.pages} · {focused.totalLinks} liên kết</span><button type="button" className="btn-quiet text-xs" disabled={focused.page+1>=focused.pages} onClick={()=>setBranchPage(value=>value+1)}>Liên kết tiếp</button></>}</div></div>}
    {hasConnections && <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Điều khiển sơ đồ">
      <button type="button" className="btn-secondary text-xs" onClick={()=>{setDirection(value=>value==="LR"?"TB":"LR");setPositions({});}}>Xếp {direction==="LR"?"dọc":"ngang"}</button>
      {meaningful.length>visibleLimit&&<button type="button" className="btn-secondary text-xs" onClick={()=>setVisibleLimit(value=>value+60)}>{compact?"Mở rộng danh sách":"Hiện thêm khái niệm"} ({Math.min(visibleLimit,meaningful.length)}/{meaningful.length})</button>}
      {collapsed.size > 0 && <button type="button" className="btn-secondary text-xs" onClick={() => setCollapsed(new Set())}>Mở tất cả nhánh</button>}
    </div>}
    {hasConnections ? <div ref={graphElement} id={graphId} className="edm-mindmap h-[440px] overflow-hidden rounded-2xl border border-primary/30 bg-surface">
      <ReactFlow onInit={setFlow} onNodesChange={onNodesChange} onNodeMouseEnter={(_, node) => setHovered(node.id)} onNodeMouseLeave={() => setHovered(null)}
        onNodeClick={(_, node) => { setSelectedId(node.id); void flow?.setCenter(node.position.x + 117, node.position.y + 70, { zoom: flow.getZoom(), duration: reduced ? 0 : 250 }); }}
        colorMode={colorMode} nodes={graph.nodes} edges={graph.edges} nodesDraggable nodesConnectable={false} fitView fitViewOptions={{ padding: 0.2 }} minZoom={0.25} maxZoom={1.6}>
        <Background gap={22} color="rgb(var(--mindmap-grid))" />
        <MiniMap className="edm-mini-map" style={{ width: 96, height: 68 }} pannable zoomable ariaLabel="Bản đồ thu nhỏ" nodeColor="rgb(var(--primary))" maskColor="rgb(var(--surface-2) / .75)"/>
        <Panel position="bottom-left"><div className="flex gap-1 rounded-xl border border-line bg-surface p-1" role="group" aria-label="Zoom sơ đồ">
          <button type="button" className="reader-control" onClick={() => { void flow?.zoomOut({ duration: reduced ? 0 : 250 }); }} aria-label="Thu nhỏ sơ đồ">−</button>
          <button type="button" className="btn-quiet !min-h-10 !py-1 text-xs" onClick={() => { void flow?.fitView({ padding: 0.2, duration: reduced ? 0 : 250 }); }}>Vừa khung</button>
          <button type="button" className="reader-control" onClick={() => { void flow?.zoomIn({ duration: reduced ? 0 : 250 }); }} aria-label="Phóng to sơ đồ">+</button>
        </div></Panel>
      </ReactFlow>
    </div> : <div className="rounded-2xl border border-warning/40 bg-warning-soft p-4 text-sm leading-7 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
      Đã tìm được một số khái niệm, nhưng chưa xác định được mối liên hệ có nguồn đối chiếu. Vì vậy hệ thống không vẽ đường nối suy đoán.
    </div>}
    {selected && <section className="edm-enter subtle-card space-y-3" aria-label="Chi tiết khái niệm">
      <h4 className="font-bold">{selected.label}</h4>
      {heatmap.has(selected.node_id) ? <MasteryBar value={heatmap.get(selected.node_id)!.value} label={`BKT của ${selected.label}`}/> : <p className="text-sm text-muted">Chưa có kết quả BKT cho khái niệm này.</p>}
      {docId && <div className="flex flex-wrap gap-2"><EvidenceButton target={{ documentId: docId, artifactId, evidenceIds: selected.evidence_ids, source: sourcePage ? { page: sourcePage } : undefined }}/>
        <Link href={studyLink(docId, "quiz", { conceptId: selected.concept_id, topic: selected.label })} className="btn-primary text-xs">Luyện ngay chủ đề này</Link>
        <Link href={studyLink(docId, "flashcards", { conceptId: selected.concept_id, topic: selected.label })} className="btn-secondary text-xs">Ôn thẻ chủ đề này</Link></div>}
    </section>}
    {hasConnections && <div className="flex flex-wrap gap-2" role="group" aria-label="Bung hoặc thu gọn nhánh kiến thức">
      {branches.map(node => <button type="button" key={node.node_id} disabled={hiddenIds.has(node.node_id)} aria-controls={graphId} aria-expanded={!collapsed.has(node.node_id)}
        className="btn-secondary max-w-full text-xs" onFocus={() => setHovered(node.node_id)} onBlur={() => setHovered(null)}
        onClick={() => setCollapsed(previous => { const next = new Set(previous); if (next.has(node.node_id)) next.delete(node.node_id); else next.add(node.node_id); return next; })}>
        <span aria-hidden="true">{collapsed.has(node.node_id) ? "+" : "−"}</span><span className="truncate">{node.label}</span>
      </button>)}
    </div>}
    <div className="rounded-2xl border border-line bg-surface-2 p-4">
      <h4 className="text-sm font-semibold text-fg">Những khái niệm tìm được</h4>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {meaningful.filter(node => nodeMatchesSearch(node.label, query)).slice(0, visibleLimit).map(node => <li key={node.node_id} className="rounded-lg bg-surface px-3 py-2 text-sm leading-6 text-fg"><button type="button" className="w-full text-left" onClick={() => setSelectedId(node.node_id)} aria-pressed={selectedId === node.node_id}>{node.label} · {heatmap.get(node.node_id)?.percent !== undefined ? `${heatmap.get(node.node_id)!.percent}% BKT` : "Chưa có BKT"}</button></li>)}
      </ul>
      {(omitted > 0 || meaningful.length > visibleLimit) && <p className="mt-3 text-xs text-muted">Đã ẩn các nhãn không phù hợp hoặc giới hạn số lượng để dễ theo dõi.</p>}
    </div>
    <p className="text-xs leading-5 text-muted">Sơ đồ chỉ biểu diễn quan hệ có bằng chứng từ tài liệu. Nếu khái niệm chưa chính xác, cần cải thiện bước trích xuất kiến thức từ PDF.</p>
  </div>;
}
