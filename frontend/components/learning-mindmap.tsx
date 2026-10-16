"use client";

import { useMemo } from "react";
import ReactFlow, { Background, Controls, MarkerType } from "@xyflow/react";
import type { Node, Edge } from "@xyflow/react";
import type { MindmapPayload } from "@/lib/types";

/** Render ONLY sourced edges. A map with isolated nodes is valid and honest. */
export function LearningMindmap({ content }: { content: MindmapPayload }) {
  const nodes = useMemo<Node[]>(() => content.nodes.map((node, i) => ({
    id: node.node_id,
    position: { x: (i % 3) * 250, y: Math.floor(i / 3) * 155 },
    data: { label: node.label },
    type: "default",
    style: { padding: 12, borderRadius: 12, maxWidth: 225, fontSize: 13, whiteSpace: "normal" },
  })), [content]);
  const edges = useMemo<Edge[]>(() => content.edges.map((edge, i) => ({
    id: `${edge.source}-${edge.target}-${i}`,
    source: edge.source, target: edge.target, label: edge.label,
    markerEnd: { type: MarkerType.ArrowClosed },
  })), [content]);
  return (
    <div>
      <div className="h-[380px] overflow-hidden rounded-2xl border border-slate-200 bg-white">
        <ReactFlow nodes={nodes} edges={edges} nodesDraggable={false} nodesConnectable={false} fitView>
          <Background />
          <Controls showInteractive={false}/>
        </ReactFlow>
      </div>
      <p className="mt-2 text-xs text-slate-500">Chỉ hiện quan hệ có nguồn xác thực. Sơ đồ có thể có nút không nối cạnh khi AI không tìm thấy bằng chứng quan hệ.</p>
    </div>
  );
}
