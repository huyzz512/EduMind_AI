import type { LearningArtifact, MasteryRecord, MindmapPayload } from "@/lib/types";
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

/** Hide only descendants in existing sourced edges; cycles cannot recurse forever. */
export function collapsedBranchNodes(edges: { source: string; target: string }[], collapsed: ReadonlySet<string>): Set<string> {
  const children = new Map<string, string[]>();
  for (const edge of edges) children.set(edge.source, [...(children.get(edge.source) ?? []), edge.target]);
  const hidden = new Set<string>();
  for (const root of collapsed) {
    const visited = new Set([root]);
    const queue = [...(children.get(root) ?? [])];
    while (queue.length) {
      const id = queue.shift()!;
      if (visited.has(id)) continue;
      visited.add(id);
      hidden.add(id);
      queue.push(...(children.get(id) ?? []));
    }
  }
  return hidden;
}

export type NodeMastery = { value: number; percent: number; category: "weak" | "medium" | "strong" };
/** Presentation bands requested by the product; server categories and BKT parameters are untouched. */
export function masteryDisplayBand(value: number): "weak" | "medium" | "strong" {
  return value < .5 ? "weak" : value < .8 ? "medium" : "strong";
}
/** Uses the server category verbatim. Missing/invalid observations remain unknown, never 0%. */
export function mapConceptMastery(nodes: { node_id: string; concept_id: string }[], records: MasteryRecord[]): Map<string, NodeMastery> {
  const byConcept = new Map(records.filter(record => typeof record.mastery === "number" && Number.isFinite(record.mastery)
    && record.mastery >= 0 && record.mastery <= 1 && ["weak", "medium", "strong"].includes(record.mastery_category))
    .map(record => [record.concept_id, record]));
  const result = new Map<string, NodeMastery>();
  for (const node of nodes) {
    const record = byConcept.get(node.concept_id);
    if (record) result.set(node.node_id, { value: record.mastery, percent: Math.round(record.mastery * 100), category: record.mastery_category });
  }
  return result;
}

export function nodeMatchesSearch(label: string, query: string): boolean {
  const normalize = (text: string) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLocaleLowerCase("vi");
  return normalize(label).includes(normalize(query.trim()));
}
