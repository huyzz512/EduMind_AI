import { Graph, layout } from "@dagrejs/dagre";

/** Layout only: no node/edge inference and no changes to evidence or concept identity. */
export function layoutGraph(nodes:{id:string;width?:number;height?:number}[], edges:{source:string;target:string}[], direction:"LR"|"TB"="LR") {
  const graph=new Graph({multigraph:true});
  graph.setGraph({rankdir:direction,nodesep:48,ranksep:100,marginx:24,marginy:24});
  graph.setDefaultEdgeLabel(()=>({}));
  const known=new Set(nodes.map(node=>node.id));
  for(const node of nodes) graph.setNode(node.id,{width:node.width??235,height:node.height??150});
  edges.forEach((edge,index)=>{if(known.has(edge.source)&&known.has(edge.target)&&edge.source!==edge.target)graph.setEdge(edge.source,edge.target,{},String(index));});
  if(nodes.length)layout(graph);
  return Object.fromEntries(nodes.map(node=>{const point=graph.node(node.id);return[node.id,{x:point.x-(node.width??235)/2,y:point.y-(node.height??150)/2}];}));
}
