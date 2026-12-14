/** Presentation only: original IDs, source links and knowledge relations stay intact. */
export const BRANCH_LIMIT = 6;
type OutlineNode = { id:string; label:string; kind:string; page:number|null; chunk_id:string|null };
export type OutlineGroup = { id:string; label:string; members:OutlineNode[] };

export function outlineGroups(nodes: readonly OutlineNode[]): OutlineGroup[] {
  const items=nodes.filter(node=>node.kind!=="document");
  if(items.length<=BRANCH_LIMIT)return [];
  const pages=new Map<number|null,OutlineNode[]>();
  for(const node of items)pages.set(node.page,[...(pages.get(node.page)??[]),node]);
  const buckets=pages.size<=BRANCH_LIMIT?[...pages.values()]:
    Array.from({length:Math.ceil(items.length/Math.ceil(items.length/BRANCH_LIMIT))},(_,i)=>
      items.slice(i*Math.ceil(items.length/BRANCH_LIMIT),(i+1)*Math.ceil(items.length/BRANCH_LIMIT)));
  return buckets.map((members,index)=>{
    const numbers=members.flatMap(node=>node.page===null?[]:[node.page]);
    const first=Math.min(...numbers),last=Math.max(...numbers);
    const label=numbers.length?(first===last?`Trang ${first}`:`Trang ${first}–${last}`):`Nhóm đề mục ${index+1}`;
    return {id:`__outline-group:${index}`,label,members};
  });
}

export function outlineBranch(nodes: readonly OutlineNode[], active:string|null, page=0) {
  const groups=outlineGroups(nodes),root=nodes.find(node=>node.kind==="document");
  const group=groups.find(group=>group.id===active);
  const pages=Math.max(1,Math.ceil((group?.members.length??0)/BRANCH_LIMIT));
  const current=Math.max(0,Math.min(pages-1,Math.floor(page)||0));
  const members=group?.members.slice(current*BRANCH_LIMIT,(current+1)*BRANCH_LIMIT)??[];
  const visible:OutlineNode[]=groups.length?[...(root?[root]:[]),...groups.map(group=>({
    id:group.id,label:group.label,kind:"group",page:null,chunk_id:null})),...members]:[...nodes];
  const edges=root?(groups.length?groups.map(group=>({source:root.id,target:group.id})):
    visible.filter(node=>node.id!==root.id).map(node=>({source:root.id,target:node.id}))):[];
  if(group)edges.push(...members.map(node=>({source:group.id,target:node.id})));
  return {nodes:visible,edges,groups,group,page:current,pages,total:nodes.filter(node=>node.kind!=="document").length};
}

export function knowledgeBranch<N extends {node_id:string},E extends {source:string;target:string}>(
  nodes:readonly N[],edges:readonly E[],selected:string|null,page=0,
) {
  const degree=new Map<string,number>();
  for(const edge of edges){degree.set(edge.source,(degree.get(edge.source)??0)+1);degree.set(edge.target,(degree.get(edge.target)??0)+1);}
  const focus=nodes.find(node=>node.node_id===selected)??[...nodes].sort((a,b)=>(degree.get(b.node_id)??0)-(degree.get(a.node_id)??0))[0];
  const incident=focus?edges.filter(edge=>edge.source===focus.node_id||edge.target===focus.node_id):[];
  const pages=Math.max(1,Math.ceil(incident.length/BRANCH_LIMIT));
  const current=Math.max(0,Math.min(pages-1,Math.floor(page)||0));
  const visibleEdges=incident.slice(current*BRANCH_LIMIT,(current+1)*BRANCH_LIMIT);
  const ids=new Set([...(focus?[focus.node_id]:[]),...visibleEdges.flatMap(edge=>[edge.source,edge.target])]);
  return {focusId:focus?.node_id??null,nodes:nodes.filter(node=>ids.has(node.node_id)),edges:visibleEdges,
    page:current,pages,totalLinks:incident.length};
}
