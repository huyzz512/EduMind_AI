"use client";

import { useMemo } from "react";
import { ReactFlow, Background, Controls, MarkerType } from "@xyflow/react";
import type { Node, Edge } from "@xyflow/react";
import type { MindmapPayload } from "@/lib/types";

/** Render ONLY sourced edges. A map with isolated nodes is valid and honest. */
export function LearningMindmap({ content }: { content: MindmapPayload }) {
  const nodes = useMemo<Node[]>(() => content.nodes.map((node, i) => ({
    id: node.node_id,
    position: { x: (i % 3) * 250, y: Math.floor(i / 3) * 155 },
    data: { label: node.label },
    type: "default",
    style: { padding: 14, borderRadius: 16, maxWidth: 225, fontSize: 13, fontWeight: 600, whiteSpace: "normal", borderColor: "#ddd6fe", background: "#f5f3ff", color: "#4c1d95", boxShadow: "0 5px 20px rgba(109, 40, 217, .07)" },
  })), [content]);
  const edges = useMemo<Edge[]>(() => content.edges.map((edge, i) => ({
    id: `${edge.source}-${edge.target}-${i}`,
    source: edge.source, target: edge.target, label: edge.label,
    markerEnd: { type: MarkerType.ArrowClosed },
  })), [content]);
  return (
    <div>
      <div className="h-[420px] overflow-hidden rounded-[22px] border border-violet-100 bg-gradient-to-br from-violet-50/50 to-white">
        <ReactFlow nodes={nodes} edges={edges} nodesDraggable={false} nodesConnectable={false} fitView>
          <Background />
          <Controls showInteractive={false}/>
        </ReactFlow>
      </div>
      <p className="mt-2 text-xs text-slate-500">Sơ đồ thể hiện những mối liên hệ tìm được trong tài liệu. Một số ý có thể chưa có liên kết.</p>
    </div>
  );
}
