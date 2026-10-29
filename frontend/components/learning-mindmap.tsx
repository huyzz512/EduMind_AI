"use client";

import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow } from "@xyflow/react";
import type { Edge, Node } from "@xyflow/react";
import { prepareMindmap } from "@/lib/mindmap-display";
import type { MindmapPayload } from "@/lib/types";

/** Never create artificial relationships. Layout prioritizes sourced connections. */
export function LearningMindmap({ content }: { content: MindmapPayload }) {
  const [colorMode, setColorMode] = useState<"light"|"dark">("light");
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

  const visibleNodes = useMemo(() => {
    const ranked = [...meaningful].sort((a,b) => Number(linked.has(b.node_id)) - Number(linked.has(a.node_id)));
    return ranked.slice(0, 18);
  }, [meaningful, linked]);
  const visibleIds = useMemo(() => new Set(visibleNodes.map(n => n.node_id)), [visibleNodes]);
  const visibleEdges = useMemo(() => supported.filter(e => visibleIds.has(e.source) && visibleIds.has(e.target)), [supported, visibleIds]);

  const graph = useMemo((): { nodes: Node[]; edges: Edge[] } => {
    const indegree = new Map(visibleNodes.map(n => [n.node_id, 0]));
    const children = new Map(visibleNodes.map(n => [n.node_id, [] as string[]]));
    for (const edge of visibleEdges) {
      indegree.set(edge.target, (indegree.get(edge.target) ?? 0) + 1);
      children.get(edge.source)?.push(edge.target);
    }
    // Root-first layering. Graphs with cycles still get a stable fallback position.
    const depth = new Map<string, number>();
    const roots = visibleNodes.filter(n => !indegree.get(n.node_id));
    const queue = roots.length ? roots.map(n => n.node_id) : [visibleNodes[0]?.node_id].filter((v): v is string => Boolean(v));
    queue.forEach(id => depth.set(id, 0));
    while (queue.length) {
      const id = queue.shift()!;
      for (const child of children.get(id) ?? []) {
        if (depth.has(child)) continue;
        depth.set(child, Math.min(3, (depth.get(id) ?? 0) + 1));
        queue.push(child);
      }
    }
    const rows = new Map<number, number>();
    const modelNodes: Node[] = visibleNodes.map(node => {
      const tier = depth.get(node.node_id) ?? 3;
      const idx = rows.get(tier) ?? 0;
      rows.set(tier, idx + 1);
      return {
        id: node.node_id,
        type: "default",
        position: { x: tier * 290, y: idx * 130 },
        data: { label: node.label },
        style: {
          padding: "14px 18px", width: 235, borderRadius: 16,
          fontSize: 13, lineHeight: 1.55, fontWeight: 600,
          whiteSpace: "normal", overflowWrap: "anywhere",
          border: "1px solid rgb(var(--mindmap-node-border))", background: "rgb(var(--mindmap-node))", color: "rgb(var(--mindmap-node-text))",
          boxShadow: "var(--shadow-panel)",
        },
      };
    });
    const modelEdges: Edge[] = visibleEdges.map((edge, i) => ({
      id: `${edge.source}-${edge.target}-${i}`,
      source: edge.source, target: edge.target,
      label: edge.label?.trim() || undefined,
      type: "smoothstep",
      animated: false,
      style: { stroke: "rgb(var(--mindmap-edge))", strokeWidth: 1.8 },
      labelStyle: { fill: "rgb(var(--text))", fontSize: 12 },
      markerEnd: { type: MarkerType.ArrowClosed, color: "rgb(var(--mindmap-edge))" },
    }));
    return { nodes: modelNodes, edges: modelEdges };
  }, [visibleNodes, visibleEdges]);

  if (!meaningful.length) {
    return <div className="rounded-2xl border border-dashed border-line bg-surface-2 px-5 py-8 text-center text-sm leading-7 text-muted dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
      Chưa trích xuất được khái niệm đủ rõ để trình bày thành sơ đồ. Hãy thử chủ đề cụ thể hơn.
    </div>;
  }

  return <div className="space-y-3">
    {hasConnections ? <div className="edm-mindmap h-[440px] overflow-hidden rounded-2xl border border-primary/30 bg-surface dark:border-slate-700 dark:bg-slate-950">
      <ReactFlow colorMode={colorMode} nodes={graph.nodes} edges={graph.edges} nodesDraggable={false} nodesConnectable={false} fitView fitViewOptions={{ padding: 0.2 }} minZoom={0.25} maxZoom={1.6}>
        <Background gap={22} color="rgb(var(--mindmap-grid))" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div> : <div className="rounded-2xl border border-warning/40 bg-warning-soft p-4 text-sm leading-7 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
      Đã tìm được một số khái niệm, nhưng chưa xác định được mối liên hệ có nguồn đối chiếu. Vì vậy hệ thống không vẽ đường nối suy đoán.
    </div>}
    <div className="rounded-2xl border border-line bg-surface-2 p-4 dark:border-slate-700 dark:bg-slate-800/70">
      <h4 className="text-sm font-semibold text-fg dark:text-slate-50">Những khái niệm tìm được</h4>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {meaningful.slice(0, 24).map(node => <li key={node.node_id} className="rounded-lg bg-surface px-3 py-2 text-sm leading-6 text-fg dark:bg-slate-900 dark:text-slate-200">{node.label}</li>)}
      </ul>
      {(omitted > 0 || meaningful.length > 24) && <p className="mt-3 text-xs text-muted dark:text-slate-300">Đã ẩn các nhãn không phù hợp hoặc giới hạn số lượng để dễ theo dõi.</p>}
    </div>
    <p className="text-xs leading-5 text-muted dark:text-slate-300">Sơ đồ chỉ biểu diễn quan hệ có bằng chứng từ tài liệu. Nếu khái niệm chưa chính xác, cần cải thiện bước trích xuất kiến thức từ PDF.</p>
  </div>;
}
