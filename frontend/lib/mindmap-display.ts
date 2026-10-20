import type { LearningArtifact, MindmapPayload } from "@/lib/types";
import { readableSentence } from "@/lib/text";

/** Only improve PRESENTATION. Do not invent concepts or unsourced edges. */
export function cleanNodeLabel(raw: string): string {
  return readableSentence(raw)
    .replace(/^[-•●]\s*/u, "")
    .replace(/\s*\(trang\s+\d+\s*\/\s*\d+\)\s*$/i, "")
    .trim();
}

export function isMeaningfulNode(label: string): boolean {
  const value = cleanNodeLabel(label);
  if (value.length < 2 || value.length > 110) return false;
  if (/^(?:\d+[.):]?|gốc\.?|trang(?:\s+\d+)?(?:\s*\/\s*\d+)?|page\s+\d+|mục\.?)$/i.test(value)) return false;
  if (/^\d+\s*\/\s*\d+$/.test(value)) return false;
  // A whole PDF paragraph or URL is not a meaningful mind-map label.
  if (/https?:\/\//i.test(value) || (value.split(/\s+/).length > 19)) return false;
  return true;
}

export function prepareMindmap(content: MindmapPayload) {
  const seen = new Set<string>();
  const nodes = content.nodes.filter(node => {
    const label = cleanNodeLabel(node.label);
    const key = label.toLocaleLowerCase("vi-VN");
    if (!isMeaningfulNode(label) || seen.has(key)) return false;
    seen.add(key);
    return true;
  }).map(node => ({ ...node, label: cleanNodeLabel(node.label) }));

  const allowed = new Set(nodes.map(n => n.node_id));
  const edges = content.edges.filter(edge =>
    allowed.has(edge.source) && allowed.has(edge.target) && edge.source !== edge.target && edge.evidence_ids?.length > 0
  );
  return { nodes, edges, omitted: content.nodes.length - nodes.length };
}

export function conceptLabelsFromArtifacts(items: LearningArtifact[]): Record<string, string> {
  const result: Record<string, string> = {};
  items.filter(item => item.status === "accepted" && item.payload?.kind === "mindmap")
    .forEach(item => {
      const map = item.payload;
      if (map?.kind !== "mindmap") return;
      prepareMindmap(map).nodes.forEach(node => {
        if (node.concept_id && !result[node.concept_id]) result[node.concept_id] = node.label;
      });
    });
  return result;
}
