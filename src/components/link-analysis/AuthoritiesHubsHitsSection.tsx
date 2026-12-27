import { useEffect, useState } from 'react';
import { analyzeCustomGraphRequest } from '../../api/linkAnalysisClient';
import type { HitsResponse, LectureGraph } from '../../types/linkAnalysis';
import { DirectedGraphSvg, type GraphNodeStyle } from './DirectedGraphSvg';
import { PRESET_LAYOUTS } from './graphLayouts';

interface AuthoritiesHubsHitsSectionProps {
  graphs: Record<string, LectureGraph>;
  initialBipartiteHits: HitsResponse;
}

const HITS_GRAPH_OPTIONS = [
  { id: 'slide8_bipartite', label: 'Bipartite Graph (Slide 8)' },
  { id: 'slide2_web', label: 'Web Graph (Slide 2)' },
  { id: 'five_page', label: '5-Page Graph (Slide 18)' },
  { id: 'assignment', label: '4-Page Graph (Slide 23)' },
] as const;

export function AuthoritiesHubsHitsSection({
  graphs,
  initialBipartiteHits,
}: AuthoritiesHubsHitsSectionProps) {
  const authGraph = graphs.slide7_authority;
  const hubGraph = graphs.slide7_hub;
  const bipartite = graphs.slide8_bipartite;

  const [selectedBipartiteNode, setSelectedBipartiteNode] = useState<string>('H2');

  // HITS query-dependent subset simulator (Slide 13 + Slide 7 definitions only)
  const [hitsGraphId, setHitsGraphId] = useState<string>('slide8_bipartite');
  const activeGraph = graphs[hitsGraphId] || bipartite;
  const [matchedNodes, setMatchedNodes] = useState<string[]>(bipartite.nodes);
  const [hitsResult, setHitsResult] = useState<HitsResponse>(initialBipartiteHits);
  const [hitsSelectedNode, setHitsSelectedNode] = useState<string | null>(null);

  useEffect(() => {
    setMatchedNodes([...activeGraph.nodes]);
    setHitsSelectedNode(null);
  }, [hitsGraphId, activeGraph.nodes]);

  useEffect(() => {
    if (matchedNodes.length === 0) {
      setHitsResult({
        nodes: [],
        edges: [],
        scores: [],
        ranked_by_authority: [],
        ranked_by_hub: [],
        note: initialBipartiteHits.note,
      });
      return;
    }
    let active = true;
    analyzeCustomGraphRequest({
      graph_id: hitsGraphId,
      selected_nodes: matchedNodes,
    })
      .then((res) => {
        if (active) setHitsResult(res.hits);
      })
      .catch(() => {
        // Keep previous scores on transient network error
      });
    return () => {
      active = false;
    };
  }, [hitsGraphId, matchedNodes, initialBipartiteHits.note]);

  const toggleMatchedNode = (node: string) => {
    setMatchedNodes((prev) =>
      prev.includes(node) ? prev.filter((n) => n !== node) : [...prev, node]
    );
  };

  // Slide 7 styles
  const authNodeStyles: Record<string, GraphNodeStyle> = {
    A: { fill: '#0F766E', radius: 30 },
  };
  ['P1', 'P2', 'P3', 'P4', 'P5'].forEach((n) => {
    authNodeStyles[n] = { label: '', fill: '#2563EB', radius: 15 };
  });

  const hubNodeStyles: Record<string, GraphNodeStyle> = {
    H: { fill: '#D97706', radius: 30 },
  };
  ['P1', 'P2', 'P3', 'P4', 'P5'].forEach((n) => {
    hubNodeStyles[n] = { label: '', fill: '#2563EB', radius: 15 };
  });

  // Slide 8 bipartite styles
  const bipartiteStyles: Record<string, GraphNodeStyle> = {};
  (bipartite.hubs || []).forEach((h) => {
    bipartiteStyles[h] = { fill: '#D97706', radius: 20 };
  });
  (bipartite.authorities || []).forEach((a) => {
    bipartiteStyles[a] = { fill: '#0F766E', radius: 20 };
  });

  const selectedBipartiteInfo = initialBipartiteHits.scores.find(
    (s) => s.node === selectedBipartiteNode
  );

  // HITS subset styles (dim unmatched pages so query-dependent scope is clear)
  const matchedSet = new Set(matchedNodes);
  const scoreMap = new Map(hitsResult.scores.map((s) => [s.node, s]));
  const hitsNodeStyles: Record<string, GraphNodeStyle> = {};
  activeGraph.nodes.forEach((n) => {
    const info = scoreMap.get(n);
    const inSubset = matchedSet.has(n);
    let fill = '#2563EB';
    if (info) {
      if (info.role === 'Authority') fill = '#0F766E';
      else if (info.role === 'Hub') fill = '#D97706';
      else if (info.role === 'Hub & Authority') fill = '#1D4ED8';
      else fill = '#64748B';
    } else if (!inSubset) {
      fill = '#CBD5E1';
    }
    hitsNodeStyles[n] = {
      fill,
      textColor: inSubset ? '#FFFFFF' : '#475569',
      radius: 21,
      dimmed: !inSubset,
      outerLabel: inSubset && info ? `in:${info.authority_score} out:${info.hub_score}` : undefined,
    };
  });

  const hitsEdgesStyled = activeGraph.edges.map(([u, v]) => ({
    from: u,
    to: v,
    dimmed: !(matchedSet.has(u) && matchedSet.has(v)),
  }));

  const hitsLayout = PRESET_LAYOUTS[hitsGraphId];

  return (
    <div className="space-y-10">
      {/* Slide 7: Authorities and Hubs */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slide 7 · Two page roles</p>
          <h2 className="text-xl font-bold text-slate-900">Authorities and Hubs</h2>
        </div>

        <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
          <div className="space-y-4">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="text-lg font-bold text-teal-800">Authority</h3>
              <span className="font-mono text-xs font-semibold text-teal-700 tabular-nums">
                in-degree = 5
              </span>
            </div>
            <DirectedGraphSvg
              nodes={authGraph.nodes}
              edges={authGraph.edges}
              positions={PRESET_LAYOUTS.slide7_authority.positions}
              width={PRESET_LAYOUTS.slide7_authority.width}
              height={PRESET_LAYOUTS.slide7_authority.height}
              nodeStyles={authNodeStyles}
              highlightMode="none"
              ariaLabel="Authority page A with five directed links pointing into it"
            />
            <div className="space-y-1 text-sm text-slate-700">
              <p className="font-semibold text-slate-900">Page A is a trusted, useful page on a topic.</p>
              <p>
                Measured by <span className="font-semibold text-red-700">in-degree</span>: links pointing in.
              </p>
            </div>
          </div>

          <div className="space-y-4">
            <div className="flex items-baseline justify-between gap-2">
              <h3 className="text-lg font-bold text-amber-700">Hub</h3>
              <span className="font-mono text-xs font-semibold text-amber-700 tabular-nums">
                out-degree = 5
              </span>
            </div>
            <DirectedGraphSvg
              nodes={hubGraph.nodes}
              edges={hubGraph.edges}
              positions={PRESET_LAYOUTS.slide7_hub.positions}
              width={PRESET_LAYOUTS.slide7_hub.width}
              height={PRESET_LAYOUTS.slide7_hub.height}
              nodeStyles={hubNodeStyles}
              highlightMode="none"
              ariaLabel="Hub page H with five directed links going out from it"
            />
            <div className="space-y-1 text-sm text-slate-700">
              <p className="font-semibold text-slate-900">Page H is an index page with many useful links.</p>
              <p>
                Measured by <span className="font-semibold text-red-700">out-degree</span>: links going out.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Slide 8: Bipartite Graph */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slide 8 · Mutual relationship</p>
          <h2 className="text-xl font-bold text-slate-900">Hubs and Authorities Form a Bipartite Graph</h2>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
          <div className="lg:col-span-3 space-y-2 text-sm text-slate-700">
            <h3 className="font-bold text-amber-700">Hubs (left)</h3>
            <p>Hubs point OUT to many pages.</p>
            <p className="text-xs text-slate-500">Click any orange hub or teal authority node to trace its links.</p>
          </div>

          <div className="lg:col-span-6 space-y-2">
            <DirectedGraphSvg
              nodes={bipartite.nodes}
              edges={bipartite.edges}
              positions={PRESET_LAYOUTS.slide8_bipartite.positions}
              width={PRESET_LAYOUTS.slide8_bipartite.width}
              height={PRESET_LAYOUTS.slide8_bipartite.height}
              nodeStyles={bipartiteStyles}
              selectedNode={selectedBipartiteNode}
              onSelectNode={setSelectedBipartiteNode}
              ariaLabel="Bipartite graph of four hubs H1 to H4 pointing to four authorities A1 to A4"
            />
          </div>

          <div className="lg:col-span-3 space-y-4 text-sm text-slate-700">
            <div className="space-y-1">
              <h3 className="font-bold text-teal-800">Authorities (right)</h3>
              <p>Authorities receive links IN from many hubs.</p>
            </div>

            {selectedBipartiteInfo && (
              <div className="border-t border-slate-200 pt-3 text-xs space-y-1.5">
                <p className="font-semibold text-slate-900">
                  Selected: <span className="font-mono">{selectedBipartiteInfo.node}</span> ({selectedBipartiteInfo.role})
                </p>
                <p className="text-slate-600 tabular-nums">
                  Out-degree (hub): <span className="font-mono font-semibold text-amber-700">{selectedBipartiteInfo.hub_score}</span>
                  {selectedBipartiteInfo.outgoing_to.length > 0 && ` → ${selectedBipartiteInfo.outgoing_to.join(', ')}`}
                </p>
                <p className="text-slate-600 tabular-nums">
                  In-degree (authority): <span className="font-mono font-semibold text-teal-700">{selectedBipartiteInfo.authority_score}</span>
                  {selectedBipartiteInfo.incoming_from.length > 0 && ` ← ${selectedBipartiteInfo.incoming_from.join(', ')}`}
                </p>
              </div>
            )}
          </div>
        </div>

        <p className="rounded-lg bg-slate-100 px-5 py-3.5 text-sm font-semibold text-slate-900 text-center">
          Good hubs point to good authorities, and good authorities are pointed to by good hubs.
        </p>
      </section>

      {/* HITS Algorithm — Strictly PDF Content Only */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div className="space-y-1 max-w-2xl">
            <p className="text-xs font-medium text-slate-500">Slides 7, 8, 13 · Query-dependent ranking</p>
            <h2 className="text-xl font-bold text-slate-900">HITS Algorithm (Lecture Scope)</h2>
            <p className="text-sm text-slate-600">
              HITS is <span className="font-semibold text-slate-900">query-dependent</span>: it measures quality and
              relevance to a given query, for some of the pages (
              <span className="font-mono text-xs text-teal-800">Query + graph → Score</span>).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {HITS_GRAPH_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setHitsGraphId(opt.id)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  hitsGraphId === opt.id
                    ? 'border-teal-700 bg-teal-50 text-teal-800'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* Toggle which pages belong to the query-matched subset */}
        <div className="space-y-2 border-y border-slate-100 py-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-medium text-slate-700">
              Select which pages match the query ({matchedNodes.length} of {activeGraph.nodes.length} included):
            </p>
            <button
              type="button"
              onClick={() => setMatchedNodes([...activeGraph.nodes])}
              className="text-xs font-medium text-blue-700 hover:underline cursor-pointer"
            >
              Include all pages
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {activeGraph.nodes.map((node) => {
              const active = matchedSet.has(node);
              return (
                <button
                  key={node}
                  type="button"
                  onClick={() => toggleMatchedNode(node)}
                  aria-pressed={active}
                  className={`rounded-md border px-2.5 py-1 font-mono text-xs font-medium transition-colors cursor-pointer ${
                    active
                      ? 'border-slate-900 bg-slate-900 text-white'
                      : 'border-slate-200 bg-white text-slate-500 hover:border-slate-300'
                  }`}
                >
                  {node}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
          <div className="lg:col-span-6 space-y-2">
            <DirectedGraphSvg
              nodes={activeGraph.nodes}
              edges={hitsEdgesStyled}
              positions={hitsLayout?.positions}
              edgeCurves={hitsLayout?.edgeCurves}
              width={hitsLayout?.width ?? 460}
              height={hitsLayout?.height ?? 310}
              nodeStyles={hitsNodeStyles}
              selectedNode={hitsSelectedNode}
              onSelectNode={(n) => setHitsSelectedNode((prev) => (prev === n ? null : n))}
              ariaLabel="Query-dependent graph subset showing Hub and Authority scores"
            />
            <p className="text-xs text-slate-500">
              Only links between matching pages are counted inside the query subset.
            </p>
          </div>

          <div className="lg:col-span-6 space-y-4">
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Page</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Authority (in-degree)</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Hub (out-degree)</th>
                    <th className="px-3 py-2.5 font-semibold">Role</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 tabular-nums">
                  {hitsResult.scores.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-4 text-center text-slate-500">
                        Select at least one page above to inspect its scores.
                      </td>
                    </tr>
                  ) : (
                    hitsResult.scores.map((row) => (
                      <tr
                        key={row.node}
                        onClick={() => setHitsSelectedNode(row.node)}
                        className={`cursor-pointer ${
                          hitsSelectedNode === row.node ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="px-3 py-2 font-mono font-semibold text-slate-900">{row.node}</td>
                        <td className="px-3 py-2 font-mono font-semibold text-right text-teal-700">
                          {row.authority_score}
                        </td>
                        <td className="px-3 py-2 font-mono font-semibold text-right text-amber-700">
                          {row.hub_score}
                        </td>
                        <td className="px-3 py-2 text-slate-700">{row.role}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {hitsResult.scores.length > 0 && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                <div>
                  <p className="font-semibold text-teal-800">Order by Authority (in-degree)</p>
                  <p className="font-mono text-slate-700 mt-0.5">{hitsResult.ranked_by_authority.join(' → ')}</p>
                </div>
                <div>
                  <p className="font-semibold text-amber-700">Order by Hub (out-degree)</p>
                  <p className="font-mono text-slate-700 mt-0.5">{hitsResult.ranked_by_hub.join(' → ')}</p>
                </div>
              </div>
            )}

            <p className="text-xs text-slate-600 leading-relaxed border-t border-slate-100 pt-3">
              {hitsResult.note}
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
