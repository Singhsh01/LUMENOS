'use client';

import { Background, Handle, Position, ReactFlow, type Node, type NodeProps } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useMemo } from 'react';
import { KINDS, thumb, words } from '@/lib/api';

export type Graph = {
  root: string;
  nodes: { id: string; type: 'asset' | 'generation' | 'context'; label: string; origin?: string; model?: string; kind?: string }[];
  edges: { id: string; from: string; to: string; rel: string; verified: boolean }[];
};
type Data = Graph['nodes'][number] & { root: boolean };

function Card({ data }: NodeProps<Node<Data>>) {
  const colour = data.type === 'generation' ? 'border-ice' : data.type === 'context' ? 'border-amber' : 'border-bone';
  return (
    <div className={`w-52 rounded-md border-l-4 bg-raised p-2.5 text-[14px] leading-snug ${colour} ${data.root ? 'ring-2 ring-bone' : ''}`}>
      <Handle type="target" position={Position.Left} className="!size-1.5 !border-0 !bg-ash" />
      {data.type === 'asset' && data.label !== 'Deleted' && <img src={thumb(data.id)} alt="" className="mb-2 h-24 w-full rounded-sm object-cover" />}
      <span className="line-clamp-2">{data.label}</span>
      <span className="text-ash">{data.type === 'generation' ? data.model : data.type === 'context' ? KINDS[data.kind ?? ''] : words(data.origin ?? '')}</span>
      <Handle type="source" position={Position.Right} className="!size-1.5 !border-0 !bg-ash" />
    </div>
  );
}
const TYPES = { card: Card };

/** Read left to right: what went in, the run that used it, what came out. */
export function Lineage({ graph }: { graph: Graph }) {
  const { nodes, edges } = useMemo(() => {
    // Stored edges point backwards ("generated from"); flip them so that time runs to the right.
    const flow = graph.edges.map((e) => ({ id: e.id, source: e.to, target: e.from, rel: e.rel, verified: e.verified }));
    const depth: Record<string, number> = Object.fromEntries(graph.nodes.map((n) => [n.id, 0]));
    for (let pass = 0; pass < graph.nodes.length; pass++) {
      let moved = false;
      for (const e of flow) if (depth[e.target] < depth[e.source] + 1) { depth[e.target] = depth[e.source] + 1; moved = true; }
      if (!moved) break;
    }
    // Context belongs right beside the first run that used it.
    for (const n of graph.nodes) if (n.type === 'context') depth[n.id] = Math.min(...flow.filter((e) => e.source === n.id).map((e) => depth[e.target])) - 1;
    const columns: Record<number, number> = {};
    const heights: Record<number, number> = {};
    for (const n of graph.nodes) heights[depth[n.id]] = (heights[depth[n.id]] ?? 0) + (n.type === 'asset' ? 190 : 96);
    const nodes: Node<Data>[] = graph.nodes.map((n) => {
      const d = depth[n.id], y = columns[d] ?? -heights[d] / 2;
      columns[d] = y + (n.type === 'asset' ? 190 : 96);
      return { id: n.id, type: 'card', position: { x: d * 300, y }, data: { ...n, root: n.id === graph.root } };
    });
    return {
      nodes,
      edges: flow.map((e) => ({
        id: e.id, source: e.source, target: e.target, style: { stroke: '#6d747c', strokeDasharray: e.verified ? undefined : '5 4' },
        label: e.rel === 'revises' ? 'revised as' : e.rel === 'uses_reference' ? 'reference' : undefined, labelStyle: { fill: '#ede8df', fontSize: 13 }, labelBgStyle: { fill: '#16191d' },
      })),
    };
  }, [graph]);
  return (
    <div className="h-[32rem] rounded-md border border-line bg-ink">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={TYPES} fitView minZoom={0.2} nodesConnectable={false} colorMode="dark" proOptions={{ hideAttribution: false }}>
        <Background color="#31363d" gap={28} />
      </ReactFlow>
    </div>
  );
}
