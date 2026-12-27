import { Minus, Plus, RotateCcw, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { analyzeCustomGraphRequest } from '../../api/linkAnalysisClient';
import type { LectureGraph, NodeDegreeInfo } from '../../types/linkAnalysis';
import { DirectedGraphSvg, type GraphEdgeStyle, type GraphNodeStyle } from './DirectedGraphSvg';
import { PRESET_LAYOUTS, computeStarLayout } from './graphLayouts';

interface LinkBasicsSectionProps {
  graphs: Record<string, LectureGraph>;
}

type LinkKindFilter = 'both' | 'navigational' | 'content';

export function LinkBasicsSection({ graphs }: LinkBasicsSectionProps) {
  const slide2 = graphs.slide2_web;
  const [selectedSlide2Node, setSelectedSlide2Node] = useState<string>('P3');
  const [linkFilter, setLinkFilter] = useState<LinkKindFilter>('both');

  // Interactive In-Degree & Out-Degree custom graph explorer (backed by Python)
  const [builderPreset, setBuilderPreset] = useState<string>('slide2_web');
  const [customNodes, setCustomNodes] = useState<string[]>(slide2.nodes);
  const [customEdges, setCustomEdges] = useState<[string, string][]>(slide2.edges);
  const [customDegrees, setCustomDegrees] = useState<NodeDegreeInfo[]>(slide2.degrees || []);
  const [selectedCustomNode, setSelectedCustomNode] = useState<string | null>('P3');
  const [newNodeName, setNewNodeName] = useState<string>('');
  const [edgeFrom, setEdgeFrom] = useState<string>(slide2.nodes[0] || '');
  const [edgeTo, setEdgeTo] = useState<string>(slide2.nodes[1] || '');
  const [builderError, setBuilderError] = useState<string | null>(null);

  // Slide 9: Popularity comparison (X low-quality vs Y high-quality)
  const [lowQualityCount, setLowQualityCount] = useState<number>(3);
  const [highQualityCount, setHighQualityCount] = useState<number>(3);

  useEffect(() => {
    let active = true;
    analyzeCustomGraphRequest({ nodes: customNodes, edges: customEdges })
      .then((res) => {
        if (active) {
          setCustomDegrees(res.degrees);
          setBuilderError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setBuilderError(err instanceof Error ? err.message : 'Unable to analyze graph');
        }
      });
    return () => {
      active = false;
    };
  }, [customNodes, customEdges]);

  const loadPresetIntoBuilder = (id: string) => {
    const g = graphs[id];
    if (!g) return;
    setBuilderPreset(id);
    setCustomNodes([...g.nodes]);
    setCustomEdges(g.edges.map((e) => [e[0], e[1]]));
    setSelectedCustomNode(g.nodes[0] || null);
    setEdgeFrom(g.nodes[0] || '');
    setEdgeTo(g.nodes[1] || g.nodes[0] || '');
    setBuilderError(null);
  };

  const handleAddNode = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = newNodeName.trim();
    if (!cleaned) return;
    if (customNodes.includes(cleaned)) {
      setBuilderError(`Page "${cleaned}" already exists.`);
      return;
    }
    if (customNodes.length >= 16) {
      setBuilderError('Graphs can have at most 16 pages.');
      return;
    }
    setBuilderPreset('custom');
    const next = [...customNodes, cleaned];
    setCustomNodes(next);
    setEdgeTo(cleaned);
    setSelectedCustomNode(cleaned);
    setNewNodeName('');
    setBuilderError(null);
  };

  const handleAddEdge = (e: React.FormEvent) => {
    e.preventDefault();
    if (!edgeFrom || !edgeTo) return;
    if (edgeFrom === edgeTo) {
      setBuilderError('A page cannot link to itself.');
      return;
    }
    if (customEdges.some(([u, v]) => u === edgeFrom && v === edgeTo)) {
      setBuilderError(`Link ${edgeFrom} → ${edgeTo} already exists.`);
      return;
    }
    setBuilderPreset('custom');
    setCustomEdges([...customEdges, [edgeFrom, edgeTo]]);
    setBuilderError(null);
  };

  const handleRemoveEdge = (from: string, to: string) => {
    setBuilderPreset('custom');
    setCustomEdges(customEdges.filter(([u, v]) => !(u === from && v === to)));
  };

  const handleRemoveNode = (node: string) => {
    if (customNodes.length <= 1) {
      setBuilderError('Keep at least 1 page in the graph.');
      return;
    }
    setBuilderPreset('custom');
    const nextNodes = customNodes.filter((n) => n !== node);
    const nextEdges = customEdges.filter(([u, v]) => u !== node && v !== node);
    setCustomNodes(nextNodes);
    setCustomEdges(nextEdges);
    if (selectedCustomNode === node) setSelectedCustomNode(nextNodes[0] || null);
    if (edgeFrom === node) setEdgeFrom(nextNodes[0] || '');
    if (edgeTo === node) setEdgeTo(nextNodes[1] || nextNodes[0] || '');
  };

  // Slide 2 selected node degree lookup
  const slide2SelectedInfo = (slide2.degrees || []).find((d) => d.node === selectedSlide2Node);

  // Slide 3 interactive link-type diagram
  const linkKindNodes = ['Article', 'Home', 'Next', 'Source', 'Topic'];
  const linkKindPositions = {
    Article: { x: 220, y: 120 },
    Home: { x: 64, y: 58 },
    Next: { x: 64, y: 182 },
    Source: { x: 376, y: 58 },
    Topic: { x: 376, y: 182 },
  };
  const linkKindNodeStyles: Record<string, GraphNodeStyle> = {
    Article: { label: 'Page', fill: '#0F172A', radius: 26 },
    Home: { label: 'Home', fill: '#64748B', radius: 22, dimmed: linkFilter === 'content' },
    Next: { label: 'Next', fill: '#64748B', radius: 22, dimmed: linkFilter === 'content' },
    Source: { label: 'Source', fill: '#0F766E', radius: 23, dimmed: linkFilter === 'navigational' },
    Topic: { label: 'Guide', fill: '#0F766E', radius: 23, dimmed: linkFilter === 'navigational' },
  };
  const linkKindEdges: GraphEdgeStyle[] = [
    { from: 'Article', to: 'Home', label: 'menu', color: '#64748B', dashed: true, dimmed: linkFilter === 'content' },
    { from: 'Article', to: 'Next', label: 'next page', color: '#64748B', dashed: true, dimmed: linkFilter === 'content' },
    { from: 'Article', to: 'Source', label: 'source', color: '#0F766E', dimmed: linkFilter === 'navigational' },
    { from: 'Article', to: 'Topic', label: 'same topic', color: '#0F766E', dimmed: linkFilter === 'navigational' },
  ];

  // Slide 9 graph builder helpers
  const buildFanPositions = (center: string, count: number) => {
    const outer = Array.from({ length: count }, (_, i) => `Q${i + 1}`);
    const positions: Record<string, { x: number; y: number }> = {
      [center]: { x: 160, y: 128 },
    };
    const startX = count === 1 ? 160 : 48;
    const endX = count === 1 ? 160 : 272;
    outer.forEach((id, i) => {
      positions[id] = {
        x: count === 1 ? 160 : startX + ((endX - startX) * i) / (count - 1),
        y: 44,
      };
    });
    return { outer, positions };
  };

  const fanX = buildFanPositions('X', lowQualityCount);
  const fanY = buildFanPositions('Y', highQualityCount);

  const fanXStyles: Record<string, GraphNodeStyle> = {
    X: { fill: '#1D4ED8', radius: 24 },
  };
  fanX.outer.forEach((id) => {
    fanXStyles[id] = { label: '', fill: '#94A3B8', radius: 13 };
  });

  const fanYStyles: Record<string, GraphNodeStyle> = {
    Y: { fill: '#1D4ED8', radius: 24 },
  };
  fanY.outer.forEach((id) => {
    fanYStyles[id] = { label: '', fill: '#D97706', radius: 19 };
  });

  const comparisonSymbol =
    lowQualityCount === highQualityCount ? '=' : lowQualityCount > highQualityCount ? '>' : '<';

  // Slide 6 well-connected vs almost isolated mini graph
  const connectedOuter = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10'];
  const connectedPos = computeStarLayout('Well', connectedOuter, 260, 170);
  const connectedStyles: Record<string, GraphNodeStyle> = {
    Well: { label: 'A', fill: '#1D4ED8', radius: 16 },
  };
  connectedOuter.forEach((n) => {
    connectedStyles[n] = { label: '', fill: '#334155', radius: 5 };
  });

  const builderLayout = builderPreset !== 'custom' ? PRESET_LAYOUTS[builderPreset] : undefined;

  return (
    <div className="space-y-10">
      {/* 1. What is link analysis? (Slides 2, 4, 5) */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Slides 2, 4, 5 · Web graph foundation</p>
          <h2 className="text-xl font-bold text-slate-900">What Is Link Analysis?</h2>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
          <div className="lg:col-span-7 space-y-3">
            <DirectedGraphSvg
              nodes={slide2.nodes}
              edges={slide2.edges}
              positions={PRESET_LAYOUTS.slide2_web.positions}
              width={PRESET_LAYOUTS.slide2_web.width}
              height={PRESET_LAYOUTS.slide2_web.height}
              defaultRadius={24}
              defaultNodeFill="#2563EB"
              selectedNode={selectedSlide2Node}
              onSelectNode={setSelectedSlide2Node}
              ariaLabel="Web graph from Slide 2 showing five web pages P1 to P5 connected by directed links"
            />
            <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600">
              <span>Click any web page node to inspect its links.</span>
              <div className="flex items-center gap-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-teal-700" aria-hidden="true" />
                  <span>Incoming link</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-600" aria-hidden="true" />
                  <span>Outgoing link</span>
                </span>
              </div>
            </div>
          </div>

          <div className="lg:col-span-5 space-y-5">
            <div className="space-y-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">The web is a graph</h3>
                <p className="text-sm text-slate-600 mt-0.5">Pages are nodes and hyperlinks are edges.</p>
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Links carry information</h3>
                <p className="text-sm text-slate-600 mt-0.5">
                  A link says: &ldquo;this other page is worth a look&rdquo;.
                </p>
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Link analysis</h3>
                <p className="text-sm text-slate-600 mt-0.5">
                  Studying the link structure to make web search better.
                </p>
              </div>
            </div>

            {slide2SelectedInfo && (
              <div className="border-t border-slate-200 pt-4 space-y-2 text-xs">
                <p className="font-semibold text-slate-900">
                  Selected page: <span className="font-mono text-blue-700">{slide2SelectedInfo.node}</span>
                </p>
                <div className="grid grid-cols-2 gap-4 font-mono tabular-nums">
                  <div>
                    <div className="font-sans text-slate-500">Links pointing in</div>
                    <div className="text-base font-semibold text-teal-700 mt-0.5">
                      {slide2SelectedInfo.in_degree}
                    </div>
                    <div className="font-sans text-slate-500 mt-0.5">
                      {slide2SelectedInfo.incoming_from.length > 0
                        ? `From ${slide2SelectedInfo.incoming_from.join(', ')}`
                        : 'None'}
                    </div>
                  </div>
                  <div>
                    <div className="font-sans text-slate-500">Links going out</div>
                    <div className="text-base font-semibold text-amber-700 mt-0.5">
                      {slide2SelectedInfo.out_degree}
                    </div>
                    <div className="font-sans text-slate-500 mt-0.5">
                      {slide2SelectedInfo.outgoing_to.length > 0
                        ? `To ${slide2SelectedInfo.outgoing_to.join(', ')}`
                        : 'None'}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Slide 4: Vote of confidence & Slide 5: 3 uses */}
        <div className="grid grid-cols-1 gap-8 border-t border-slate-200 pt-6 lg:grid-cols-12 items-start">
          <div className="lg:col-span-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">A link is a vote of confidence (Slide 4)</h3>
            <DirectedGraphSvg
              nodes={['p', 'q']}
              edges={[{ from: 'p', to: 'q', label: 'p recommends q', color: '#0F172A' }]}
              positions={PRESET_LAYOUTS.slide4_vote.positions}
              width={PRESET_LAYOUTS.slide4_vote.width}
              height={PRESET_LAYOUTS.slide4_vote.height}
              defaultRadius={24}
              nodeStyles={{
                p: { fill: '#2563EB' },
                q: { fill: '#D97706' },
              }}
              highlightMode="none"
              ariaLabel="Directed edge from p to q showing p recommends q"
            />
            <p className="text-xs text-slate-600">
              So <span className="font-mono font-semibold text-slate-900">q</span> gains authority. Works on any
              graph: Web, Twitter, Facebook.
            </p>
          </div>

          <div className="lg:col-span-7 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900">Three steps of link analysis ranking</h3>
            <ol className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-xs text-slate-600">
              <li className="space-y-1">
                <span className="font-mono font-semibold text-blue-700">01</span>
                <p className="font-semibold text-slate-900">Model the data as a graph</p>
                <p>Pages, users or posts are nodes.</p>
              </li>
              <li className="space-y-1">
                <span className="font-mono font-semibold text-amber-700">02</span>
                <p className="font-semibold text-slate-900">Read each edge p to q as a recommendation</p>
                <p>p says &ldquo;q is important&rdquo;.</p>
              </li>
              <li className="space-y-1">
                <span className="font-mono font-semibold text-teal-700">03</span>
                <p className="font-semibold text-slate-900">Give every node an authority score</p>
                <p>Computed from the whole graph of recommendations.</p>
              </li>
            </ol>

            <div className="border-t border-slate-100 pt-4">
              <h3 className="text-sm font-semibold text-slate-900 mb-3">What is link analysis used for? (Slide 5)</h3>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 text-xs text-slate-600">
                <div>
                  <p className="font-semibold text-slate-900">Crawling</p>
                  <p className="mt-0.5">Which pages should we download and add to the collection?</p>
                </div>
                <div>
                  <p className="font-semibold text-slate-900">Ranking</p>
                  <p className="mt-0.5">In what order do we show the pages that match a query?</p>
                </div>
                <div>
                  <p className="font-semibold text-slate-900">Classification</p>
                  <p className="mt-0.5">Which topic or category does a page belong to?</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Two Kinds of Links (Slide 3) */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Slide 3 · Link types and ranking value</p>
            <h2 className="text-xl font-bold text-slate-900">Two Kinds of Links</h2>
          </div>

          <div className="inline-flex items-center gap-1 rounded-lg bg-slate-100 p-1" role="group" aria-label="Filter link type">
            {(
              [
                { id: 'both', label: 'Show Both' },
                { id: 'navigational', label: 'Navigational' },
                { id: 'content', label: 'Content' },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setLinkFilter(opt.id)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  linkFilter === opt.id
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
          <div className="lg:col-span-6">
            <DirectedGraphSvg
              nodes={linkKindNodes}
              edges={linkKindEdges}
              positions={linkKindPositions}
              width={440}
              height={240}
              nodeStyles={linkKindNodeStyles}
              highlightMode="none"
              ariaLabel="Comparison of dashed navigational links and solid content links leaving a web page"
            />
          </div>

          <div className="lg:col-span-6 divide-y divide-slate-200">
            <div className={`pb-5 space-y-1.5 transition-opacity ${linkFilter === 'content' ? 'opacity-45' : 'opacity-100'}`}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-slate-900">Navigational links</h3>
                <span className="text-xs font-semibold text-slate-600">Little ranking value</span>
              </div>
              <p className="text-sm text-slate-600">
                Help the reader move around inside a site, e.g. &ldquo;Back to home&rdquo; or &ldquo;Next page&rdquo;.
              </p>
              <p className="text-xs text-slate-500">
                <span className="font-semibold text-slate-700">Example:</span> a &ldquo;Home&rdquo; button in a menu
              </p>
            </div>

            <div className={`pt-5 space-y-1.5 transition-opacity ${linkFilter === 'navigational' ? 'opacity-45' : 'opacity-100'}`}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-slate-900">Content links</h3>
                <span className="text-xs font-semibold text-teal-700">High ranking value</span>
              </div>
              <p className="text-sm text-slate-600">
                Point to pages whose content adds to this page, usually on the same topic and of high quality.
              </p>
              <p className="text-xs text-slate-500">
                <span className="font-semibold text-slate-700">Example:</span> an article linking to its source
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* 3. In-Degree & Out-Degree Interactive Explorer (Slides 6 & 7) */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Slides 6–7 · Measuring links into and out of pages</p>
            <h2 className="text-xl font-bold text-slate-900">In-Degree and Out-Degree Explorer</h2>
            <p className="text-xs text-slate-600 mt-1">
              In-degree counts links pointing in. Out-degree counts links going out. Load a lecture graph or add your own pages and links.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { id: 'slide2_web', label: 'Slide 2 (5 pages)' },
                { id: 'five_page', label: 'Slide 18 (5 pages)' },
                { id: 'eight_page', label: 'Slide 20 (8 pages)' },
                { id: 'assignment', label: 'Slide 23 (4 pages)' },
              ] as const
            ).map((preset) => (
              <button
                key={preset.id}
                type="button"
                onClick={() => loadPresetIntoBuilder(preset.id)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  builderPreset === preset.id
                    ? 'border-blue-700 bg-blue-50 text-blue-700'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {/* Slide 6: Not all pages are equal */}
        <div className="grid grid-cols-1 gap-6 border-y border-slate-100 py-5 md:grid-cols-12 items-center">
          <div className="md:col-span-4">
            <DirectedGraphSvg
              nodes={['Well', ...connectedOuter]}
              edges={connectedOuter.map((n) => [n, 'Well'] as [string, string])}
              positions={connectedPos}
              width={260}
              height={170}
              nodeStyles={connectedStyles}
              defaultEdgeColor="#64748B"
              highlightMode="none"
              ariaLabel="A very well-connected page receiving 10 incoming links"
            />
            <p className="text-xs text-slate-500 text-center mt-1.5">Well-connected page (10 in-links)</p>
          </div>
          <div className="md:col-span-3">
            <DirectedGraphSvg
              nodes={['Iso', 'P']}
              edges={[['P', 'Iso']]}
              positions={{ P: { x: 75, y: 120 }, Iso: { x: 185, y: 60 } }}
              width={260}
              height={170}
              nodeStyles={{
                Iso: { label: 'B', fill: '#DC2626', radius: 14 },
                P: { label: '', fill: '#334155', radius: 6 },
              }}
              defaultEdgeColor="#64748B"
              highlightMode="none"
              ariaLabel="An almost isolated page receiving 1 incoming link"
            />
            <p className="text-xs text-slate-500 text-center mt-1.5">Almost isolated page (1 in-link)</p>
          </div>
          <div className="md:col-span-5 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900">Not all pages are equal (Slide 6)</h3>
            <p className="text-sm text-slate-600">
              What is the simplest way to measure the importance of a page?
            </p>
            <p className="text-sm text-slate-700">
              <span className="font-semibold text-slate-900">First idea:</span> count how many pages link to it
              (its in-links). Simple, but is it enough? See Ranking by Popularity below.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
          <div className="lg:col-span-6 space-y-4">
            <DirectedGraphSvg
              nodes={customNodes}
              edges={customEdges}
              positions={builderLayout?.positions}
              edgeCurves={builderLayout?.edgeCurves}
              width={builderLayout?.width ?? 460}
              height={builderLayout?.height ?? 310}
              defaultRadius={customNodes.length > 8 ? 17 : 21}
              selectedNode={selectedCustomNode}
              onSelectNode={setSelectedCustomNode}
              ariaLabel="Interactive directed web graph showing incoming and outgoing links"
            />

            {/* Simple Add Page & Add Link controls */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <form onSubmit={handleAddNode} className="flex items-center gap-2">
                <input
                  type="text"
                  value={newNodeName}
                  onChange={(e) => setNewNodeName(e.target.value)}
                  placeholder="New page (e.g. P6)"
                  maxLength={12}
                  aria-label="New page name"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1 rounded-lg bg-blue-700 px-3 py-2 text-xs font-medium text-white hover:bg-blue-800 whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Add Page</span>
                </button>
              </form>

              <form onSubmit={handleAddEdge} className="flex items-center gap-2">
                <select
                  value={edgeFrom}
                  onChange={(e) => setEdgeFrom(e.target.value)}
                  aria-label="Link source page"
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                >
                  {customNodes.map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
                <span className="text-xs font-mono text-slate-500">→</span>
                <select
                  value={edgeTo}
                  onChange={(e) => setEdgeTo(e.target.value)}
                  aria-label="Link target page"
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                >
                  {customNodes.map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
                <button
                  type="submit"
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap shrink-0 cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Add Link</span>
                </button>
              </form>
            </div>

            {builderError && (
              <p className="text-xs font-medium text-red-700" role="alert">
                {builderError}
              </p>
            )}
          </div>

          <div className="lg:col-span-6 space-y-4">
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Page</th>
                    <th className="px-3 py-2.5 font-semibold text-right">In-degree</th>
                    <th className="px-3 py-2.5 font-semibold">Incoming from</th>
                    <th className="px-3 py-2.5 font-semibold text-right">Out-degree</th>
                    <th className="px-3 py-2.5 font-semibold">Outgoing to</th>
                    <th className="px-2 py-2.5 font-semibold text-right">Remove</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 tabular-nums">
                  {customDegrees.map((row) => (
                    <tr
                      key={row.node}
                      onClick={() => setSelectedCustomNode(row.node)}
                      className={`cursor-pointer transition-colors ${
                        selectedCustomNode === row.node ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                      }`}
                    >
                      <td className="px-3 py-2 font-mono font-semibold text-slate-900">{row.node}</td>
                      <td className="px-3 py-2 font-mono font-semibold text-right text-teal-700">{row.in_degree}</td>
                      <td className="px-3 py-2 text-slate-600 font-mono">
                        {row.incoming_from.length > 0 ? row.incoming_from.join(', ') : '—'}
                      </td>
                      <td className="px-3 py-2 font-mono font-semibold text-right text-amber-700">{row.out_degree}</td>
                      <td className="px-3 py-2 text-slate-600 font-mono">
                        {row.outgoing_to.length > 0 ? row.outgoing_to.join(', ') : '—'}
                      </td>
                      <td className="px-2 py-2 text-right">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleRemoveNode(row.node);
                          }}
                          aria-label={`Remove page ${row.node}`}
                          className="inline-flex items-center justify-center rounded p-1 text-slate-400 hover:text-red-600 cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {customEdges.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-xs font-medium text-slate-600">
                  Directed links ({customEdges.length}) — click to remove:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {customEdges.map(([u, v]) => (
                    <button
                      key={`${u}->${v}`}
                      type="button"
                      onClick={() => handleRemoveEdge(u, v)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 font-mono text-xs text-slate-700 hover:border-red-300 hover:bg-red-50 hover:text-red-700 transition-colors cursor-pointer"
                    >
                      <span>{u} → {v}</span>
                      <span aria-hidden="true">×</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* 4. Ranking by Popularity (Slide 9) */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Slide 9 · Why link quality matters</p>
            <h2 className="text-xl font-bold text-slate-900">Rank by Popularity</h2>
            <p className="text-sm text-slate-600 mt-1">
              Idea: the more links point to a page, the better (more popular) the page.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setLowQualityCount(3);
              setHighQualityCount(3);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap shrink-0 cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Reset (3 vs 3)</span>
          </button>
        </div>

        <div className="grid grid-cols-1 gap-6 md:grid-cols-11 items-center">
          <div className="md:col-span-5 space-y-3">
            <DirectedGraphSvg
              nodes={['X', ...fanX.outer]}
              edges={fanX.outer.map((id) => [id, 'X'] as [string, string])}
              positions={fanX.positions}
              width={320}
              height={176}
              nodeStyles={fanXStyles}
              highlightMode="none"
              ariaLabel={`Page X receiving ${lowQualityCount} links from low-quality pages`}
            />
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-slate-700">
                {lowQualityCount} link{lowQualityCount === 1 ? '' : 's'} from low-quality pages
              </span>
              <div className="inline-flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setLowQualityCount((c) => Math.max(1, c - 1))}
                  aria-label="Decrease low-quality links to X"
                  className="inline-flex h-7 w-7 items-center justify-center rounded border border-slate-200 text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="w-6 text-center font-mono font-semibold text-slate-900 tabular-nums">
                  {lowQualityCount}
                </span>
                <button
                  type="button"
                  onClick={() => setLowQualityCount((c) => Math.min(6, c + 1))}
                  aria-label="Increase low-quality links to X"
                  className="inline-flex h-7 w-7 items-center justify-center rounded border border-slate-200 text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>

          <div className="md:col-span-1 flex flex-col items-center justify-center text-center">
            <span className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-amber-600 font-mono text-xl font-bold text-white">
              {comparisonSymbol}
            </span>
            <span className="mt-1.5 text-xs text-slate-500 whitespace-nowrap">By count</span>
          </div>

          <div className="md:col-span-5 space-y-3">
            <DirectedGraphSvg
              nodes={['Y', ...fanY.outer]}
              edges={fanY.outer.map((id) => [id, 'Y'] as [string, string])}
              positions={fanY.positions}
              width={320}
              height={176}
              nodeStyles={fanYStyles}
              highlightMode="none"
              ariaLabel={`Page Y receiving ${highQualityCount} links from high-quality pages`}
            />
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-slate-700">
                {highQualityCount} link{highQualityCount === 1 ? '' : 's'} from high-quality pages
              </span>
              <div className="inline-flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setHighQualityCount((c) => Math.max(1, c - 1))}
                  aria-label="Decrease high-quality links to Y"
                  className="inline-flex h-7 w-7 items-center justify-center rounded border border-slate-200 text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <span className="w-6 text-center font-mono font-semibold text-slate-900 tabular-nums">
                  {highQualityCount}
                </span>
                <button
                  type="button"
                  onClick={() => setHighQualityCount((c) => Math.min(6, c + 1))}
                  aria-label="Increase high-quality links to Y"
                  className="inline-flex h-7 w-7 items-center justify-center rounded border border-slate-200 text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-lg bg-slate-900 px-5 py-4 text-sm text-slate-100 leading-relaxed">
          <span className="font-semibold text-amber-300">Problem:</span>{' '}
          {lowQualityCount === highQualityCount
            ? `Every link counts the same (${lowQualityCount} = ${highQualityCount}), so X and Y look equal.`
            : lowQualityCount > highQualityCount
            ? `Counting only in-links ranks X (${lowQualityCount}) above Y (${highQualityCount}), ignoring link quality.`
            : `Here Y has more links (${highQualityCount} vs ${lowQualityCount}), yet simple counting still ignores source quality.`}{' '}
          Better: a link from an important page is worth more. Good authorities are pointed to by good authorities (a
          recursive definition).
        </div>
      </section>
    </div>
  );
}
