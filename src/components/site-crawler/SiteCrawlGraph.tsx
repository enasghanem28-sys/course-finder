import { ArrowDownLeft, ArrowUpRight, ExternalLink, FileText } from 'lucide-react';
import { useMemo, useState } from 'react';
import { isSafeHttpUrl } from '../../api/siteCrawlerClient';
import type { CrawlGraphData, CrawlGraphNode } from '../../types/siteCrawler';
import { DirectedGraphSvg, type GraphNodeStyle } from '../link-analysis/DirectedGraphSvg';
import { computeCircleLayout, type Point2D } from '../link-analysis/graphLayouts';

interface SiteCrawlGraphProps {
  graph: CrawlGraphData;
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
  onViewPageContent: (nodeId: string) => void;
}

type LayoutMode = 'depth' | 'circular';
type SortMode = 'order' | 'in' | 'out';

const GRAPH_WIDTH = 760;
const BASE_GRAPH_HEIGHT = 440;
const MAX_PER_ROW = 9;
const COMPACT_NODE_LIMIT = 24;

function truncateLabel(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  return `${text.slice(0, maxLen - 1)}…`;
}

function computeDepthLayeredLayout(
  nodes: CrawlGraphNode[],
  width: number
): { positions: Record<string, Point2D>; height: number } {
  const byDepth = new Map<number, CrawlGraphNode[]>();
  for (const node of nodes) {
    const list = byDepth.get(node.depth) ?? [];
    list.push(node);
    byDepth.set(node.depth, list);
  }

  const sortedDepths = Array.from(byDepth.keys()).sort((a, b) => a - b);
  const rows: CrawlGraphNode[][] = [];

  // Split wide depth layers into gentle sub-rows so nodes never overlap
  for (const depth of sortedDepths) {
    const group = byDepth.get(depth) ?? [];
    if (group.length <= MAX_PER_ROW) {
      rows.push(group);
    } else {
      const subRowCount = Math.ceil(group.length / MAX_PER_ROW);
      const perSub = Math.ceil(group.length / subRowCount);
      for (let i = 0; i < group.length; i += perSub) {
        rows.push(group.slice(i, i + perSub));
      }
    }
  }

  const height = Math.max(BASE_GRAPH_HEIGHT, 96 + rows.length * 88);
  const topPad = 56;
  const bottomPad = 62;
  const usableHeight = Math.max(1, height - topPad - bottomPad);
  const positions: Record<string, Point2D> = {};

  rows.forEach((row, rowIndex) => {
    const y =
      rows.length === 1
        ? height / 2
        : topPad + (usableHeight * rowIndex) / (rows.length - 1);
    const sidePad = row.length === 1 ? width / 2 : Math.max(48, Math.min(96, width / (row.length + 1.5)));
    const usableWidth = Math.max(0, width - sidePad * 2);

    row.forEach((node, colIndex) => {
      const x =
        row.length === 1
          ? width / 2
          : sidePad + (usableWidth * colIndex) / (row.length - 1);
      // Slight vertical stagger on dense rows makes horizontal edges easier to trace
      const stagger = row.length >= 6 ? (colIndex % 2 === 0 ? -10 : 10) : 0;
      positions[node.id] = { x, y: y + stagger };
    });
  });

  return { positions, height };
}

function getNodeFill(node: CrawlGraphNode): string {
  if (node.depth === 0) return '#1D4ED8';
  if (node.in_degree > node.out_degree) return '#0F766E';
  if (node.out_degree > node.in_degree) return '#D97706';
  return '#334155';
}

function getRoleSummary(node: CrawlGraphNode): string {
  if (node.depth === 0) return 'Seed page (starting node)';
  if (node.in_degree === 0 && node.out_degree === 0) return 'Isolated crawled node';
  if (node.in_degree > node.out_degree) return 'More incoming links (Authority-leaning)';
  if (node.out_degree > node.in_degree) return 'More outgoing links (Hub-leaning)';
  return 'Balanced incoming and outgoing links';
}

export function SiteCrawlGraph({
  graph,
  selectedNodeId,
  onSelectNode,
  onViewPageContent,
}: SiteCrawlGraphProps) {
  const [layoutMode, setLayoutMode] = useState<LayoutMode>('depth');
  const [sortMode, setSortMode] = useState<SortMode>('order');
  const [showAllNodes, setShowAllNodes] = useState<boolean>(false);

  const nodeMap = useMemo(() => {
    const map = new Map<string, CrawlGraphNode>();
    for (const node of graph.nodes) {
      map.set(node.id, node);
    }
    return map;
  }, [graph.nodes]);

  const activeNodeId = useMemo(() => {
    if (selectedNodeId && nodeMap.has(selectedNodeId)) return selectedNodeId;
    return graph.nodes.length > 0 ? graph.nodes[0].id : null;
  }, [selectedNodeId, nodeMap, graph.nodes]);

  const activeNode = activeNodeId ? nodeMap.get(activeNodeId) ?? null : null;

  // Limit displayed nodes by default on larger crawls to keep the canvas legible
  const { visibleNodes, visibleEdges, isFiltered } = useMemo(() => {
    const canFilter = graph.nodes.length > COMPACT_NODE_LIMIT;
    if (!canFilter || showAllNodes) {
      return { visibleNodes: graph.nodes, visibleEdges: graph.edges, isFiltered: false };
    }
    const ranked = graph.nodes
      .slice()
      .sort((a, b) => b.in_degree - a.in_degree || b.out_degree - a.out_degree || a.depth - b.depth);
    const keepIds = new Set(ranked.slice(0, COMPACT_NODE_LIMIT).map((n) => n.id));
    if (activeNodeId) keepIds.add(activeNodeId);
    const seed = graph.nodes.find((n) => n.depth === 0);
    if (seed) keepIds.add(seed.id);

    const nodes = graph.nodes.filter((n) => keepIds.has(n.id));
    const edges = graph.edges.filter(([from, to]) => keepIds.has(from) && keepIds.has(to));
    return { visibleNodes: nodes, visibleEdges: edges, isFiltered: true };
  }, [graph.nodes, graph.edges, showAllNodes, activeNodeId]);

  const { positions, svgHeight } = useMemo(() => {
    const ids = visibleNodes.map((n) => n.id);
    if (layoutMode === 'circular') {
      const h = visibleNodes.length > 20 ? 520 : BASE_GRAPH_HEIGHT;
      return { positions: computeCircleLayout(ids, GRAPH_WIDTH, h), svgHeight: h };
    }
    const layered = computeDepthLayeredLayout(visibleNodes, GRAPH_WIDTH);
    return { positions: layered.positions, svgHeight: layered.height };
  }, [visibleNodes, layoutMode]);

  const nodeStyles = useMemo(() => {
    const maxIn = Math.max(1, ...visibleNodes.map((n) => n.in_degree));
    const dense = visibleNodes.length > 20;
    const styles: Record<string, GraphNodeStyle> = {};
    for (const node of visibleNodes) {
      const minR = dense ? 13 : 16;
      const maxR = dense ? 22 : 26;
      const radius = minR + (node.in_degree / maxIn) * (maxR - minR);
      styles[node.id] = {
        label: node.id,
        radius,
        fill: getNodeFill(node),
        outerLabel: visibleNodes.length <= 16 ? truncateLabel(node.short_path, 14) : undefined,
      };
    }
    return styles;
  }, [visibleNodes]);

  const { incomingNodes, outgoingNodes } = useMemo(() => {
    if (!activeNodeId) return { incomingNodes: [], outgoingNodes: [] };
    const inc: CrawlGraphNode[] = [];
    const out: CrawlGraphNode[] = [];
    for (const [from, to] of graph.edges) {
      if (to === activeNodeId) {
        const src = nodeMap.get(from);
        if (src) inc.push(src);
      }
      if (from === activeNodeId) {
        const dst = nodeMap.get(to);
        if (dst) out.push(dst);
      }
    }
    return { incomingNodes: inc, outgoingNodes: out };
  }, [activeNodeId, graph.edges, nodeMap]);

  const sortedRows = useMemo(() => {
    const copy = graph.nodes.slice();
    if (sortMode === 'in') {
      copy.sort((a, b) => b.in_degree - a.in_degree || b.out_degree - a.out_degree);
    } else if (sortMode === 'out') {
      copy.sort((a, b) => b.out_degree - a.out_degree || b.in_degree - a.in_degree);
    }
    return copy;
  }, [graph.nodes, sortMode]);

  if (graph.nodes.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
        <p className="text-sm font-medium text-slate-900">No crawled pages to visualize yet</p>
        <p className="mt-1 text-sm text-slate-500">
          As soon as pages are crawled, each page appears as a node and internal hyperlinks appear as directed edges.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Directed Graph Canvas */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-8 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Crawled Website Link Graph</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Each page is a node; each internal hyperlink between crawled pages is a directed edge. Click a node to inspect its connections.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5" role="group" aria-label="Graph layout">
                <button
                  type="button"
                  onClick={() => setLayoutMode('depth')}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                    layoutMode === 'depth'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  By Depth
                </button>
                <button
                  type="button"
                  onClick={() => setLayoutMode('circular')}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                    layoutMode === 'circular'
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Circular
                </button>
              </div>

              {graph.nodes.length > COMPACT_NODE_LIMIT && (
                <button
                  type="button"
                  onClick={() => setShowAllNodes((prev) => !prev)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  {showAllNodes ? `Top ${COMPACT_NODE_LIMIT} by in-degree` : `Show all ${graph.nodes.length}`}
                </button>
              )}
            </div>
          </div>

          <DirectedGraphSvg
            nodes={visibleNodes.map((n) => n.id)}
            edges={visibleEdges}
            positions={positions}
            width={GRAPH_WIDTH}
            height={svgHeight}
            nodeStyles={nodeStyles}
            selectedNode={activeNodeId}
            onSelectNode={onSelectNode}
            highlightMode="inout"
            ariaLabel={`Directed website graph with ${visibleNodes.length} crawled pages and ${visibleEdges.length} internal hyperlinks`}
            className="w-full h-auto rounded-lg border border-slate-200 bg-slate-50/80"
          />

          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-blue-700" aria-hidden="true" />
                Seed page
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-teal-700" aria-hidden="true" />
                Higher in-degree (Authority)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-amber-600" aria-hidden="true" />
                Higher out-degree (Hub)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-slate-700" aria-hidden="true" />
                Balanced
              </span>
            </div>
            <span className="font-mono tabular-nums text-slate-500">
              {isFiltered
                ? `Showing ${visibleNodes.length} of ${graph.nodes.length} nodes · ${visibleEdges.length} edges`
                : `${visibleNodes.length} nodes · ${visibleEdges.length} directed edges`}
            </span>
          </div>
        </div>

        {/* Selected Node Inspector */}
        <aside className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-4 space-y-5">
          {activeNode ? (
            <>
              <div className="space-y-1.5 border-b border-slate-100 pb-4">
                <div className="flex items-center justify-between gap-2 text-xs text-slate-500">
                  <span className="font-mono font-semibold text-slate-900">{activeNode.id}</span>
                  <span className="font-mono tabular-nums">Depth {activeNode.depth}</span>
                </div>
                <h3 className="text-base font-semibold text-slate-900 leading-snug break-words">
                  {activeNode.title}
                </h3>
                {isSafeHttpUrl(activeNode.url) ? (
                  <a
                    href={activeNode.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-start gap-1 text-xs text-blue-700 hover:underline break-all"
                  >
                    <span>{activeNode.url}</span>
                    <ExternalLink className="h-3 w-3 shrink-0 mt-0.5" aria-hidden="true" />
                  </a>
                ) : (
                  <p className="text-xs text-slate-500 break-all">{activeNode.url}</p>
                )}
                <p className="text-xs text-slate-600 pt-1">{getRoleSummary(activeNode)}</p>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-teal-700">
                    <ArrowDownLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    In-degree
                  </div>
                  <p className="mt-1 text-2xl font-bold font-mono tabular-nums text-slate-900">
                    {activeNode.in_degree}
                  </p>
                  <p className="text-xs text-slate-500">Links in · Authority</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-amber-700">
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    Out-degree
                  </div>
                  <p className="mt-1 text-2xl font-bold font-mono tabular-nums text-slate-900">
                    {activeNode.out_degree}
                  </p>
                  <p className="text-xs text-slate-500">Links out · Hub</p>
                </div>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Incoming from ({incomingNodes.length})
                </h4>
                {incomingNodes.length === 0 ? (
                  <p className="text-xs text-slate-500">No crawled pages link to this node yet.</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
                    {incomingNodes.map((src) => (
                      <button
                        key={src.id}
                        type="button"
                        onClick={() => onSelectNode(src.id)}
                        title={src.title}
                        className="rounded border border-teal-200 bg-teal-50/70 px-2 py-1 text-xs font-mono text-teal-800 hover:bg-teal-100 transition-colors cursor-pointer"
                      >
                        {src.id}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Outgoing to ({outgoingNodes.length})
                </h4>
                {outgoingNodes.length === 0 ? (
                  <p className="text-xs text-slate-500">No links to other crawled pages.</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
                    {outgoingNodes.map((dst) => (
                      <button
                        key={dst.id}
                        type="button"
                        onClick={() => onSelectNode(dst.id)}
                        title={dst.title}
                        className="rounded border border-amber-200 bg-amber-50/70 px-2 py-1 text-xs font-mono text-amber-800 hover:bg-amber-100 transition-colors cursor-pointer"
                      >
                        {dst.id}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => onViewPageContent(activeNode.id)}
                className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800 transition-colors cursor-pointer"
              >
                <FileText className="h-4 w-4" aria-hidden="true" />
                View Full Content
              </button>
            </>
          ) : null}
        </aside>
      </div>

      {/* Node Degree Table */}
      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">In-Degree &amp; Out-Degree Table</h3>
            <p className="text-xs text-slate-500">
              Counts directed links among crawled pages (node size in the graph reflects in-degree).
            </p>
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-slate-600">
            <span>Sort by</span>
            <select
              value={sortMode}
              onChange={(e) => setSortMode(e.target.value as SortMode)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-blue-600 focus:outline-none"
            >
              <option value="order">Crawl order</option>
              <option value="in">Highest in-degree</option>
              <option value="out">Highest out-degree</option>
            </select>
          </label>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-600">
              <tr>
                <th className="px-5 py-2.5">Node</th>
                <th className="px-4 py-2.5">Page Title &amp; Path</th>
                <th className="px-4 py-2.5 text-right">Depth</th>
                <th className="px-4 py-2.5 text-right text-teal-700">In-degree</th>
                <th className="px-4 py-2.5 text-right text-amber-700">Out-degree</th>
                <th className="px-5 py-2.5 text-right">Content</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sortedRows.map((node) => {
                const isSelected = node.id === activeNodeId;
                return (
                  <tr
                    key={node.id}
                    onClick={() => onSelectNode(node.id)}
                    className={`cursor-pointer transition-colors ${
                      isSelected ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                    }`}
                  >
                    <td className="px-5 py-2.5 font-mono text-xs font-semibold text-slate-900 whitespace-nowrap">
                      {node.id}
                    </td>
                    <td className="px-4 py-2.5 min-w-[220px]">
                      <p className="font-medium text-slate-900 line-clamp-1">{node.title}</p>
                      <p className="text-xs font-mono text-slate-500 line-clamp-1">{node.short_path}</p>
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-xs text-slate-600">
                      {node.depth}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-xs font-semibold text-teal-700">
                      {node.in_degree}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono tabular-nums text-xs font-semibold text-amber-700">
                      {node.out_degree}
                    </td>
                    <td className="px-5 py-2.5 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onViewPageContent(node.id);
                        }}
                        className="text-xs font-medium text-blue-700 hover:underline cursor-pointer"
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
