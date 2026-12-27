import { ChevronLeft, ChevronRight, Pause, Play, Plus, RotateCcw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { runPageRankRequest } from '../../api/linkAnalysisClient';
import type {
  LectureGraph,
  NodeDegreeInfo,
  PageRankIterationRecord,
  PageRankResponse,
  Slide16Example,
} from '../../types/linkAnalysis';
import { DirectedGraphSvg, type GraphNodeStyle } from './DirectedGraphSvg';
import { PRESET_LAYOUTS } from './graphLayouts';

interface PageRankSectionProps {
  graphs: Record<string, LectureGraph>;
  slide16: Slide16Example;
  slide16Degrees: NodeDegreeInfo[];
}

const LINE_COLORS = [
  '#1D4ED8',
  '#DC2626',
  '#0F766E',
  '#D97706',
  '#7C3AED',
  '#0284C7',
  '#059669',
  '#BE123C',
];

const SIM_PRESETS = [
  { id: 'five_page', label: '5-Page (Slide 18)' },
  { id: 'eight_page', label: '8-Page (Slide 20)' },
  { id: 'assignment', label: '4-Page (Slide 23)' },
  { id: 'slide2_web', label: 'Web Graph (Slide 2)' },
] as const;

function ConvergenceChart({
  nodes,
  history,
  activeIteration,
}: {
  nodes: string[];
  history: PageRankIterationRecord[];
  activeIteration: number;
}) {
  if (history.length < 2) return null;
  const width = 560;
  const height = 210;
  const pad = { top: 18, right: 20, bottom: 32, left: 46 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const maxIter = history[history.length - 1].iteration;
  let maxVal = 0.01;
  for (const row of history) {
    for (const n of nodes) {
      maxVal = Math.max(maxVal, row.weights[n]?.decimal ?? 0);
    }
  }
  const yMax = Math.min(1, Math.ceil(maxVal * 10) / 10 + 0.05);

  const toX = (iter: number) => pad.left + (iter / Math.max(maxIter, 1)) * innerW;
  const toY = (val: number) => pad.top + (1 - val / yMax) * innerH;

  const yTicks = [0, yMax * 0.25, yMax * 0.5, yMax * 0.75, yMax];
  const xStep = Math.max(1, Math.ceil(maxIter / 8));
  const xTicks: number[] = [];
  for (let i = 0; i <= maxIter; i += xStep) xTicks.push(i);
  if (xTicks[xTicks.length - 1] !== maxIter) xTicks.push(maxIter);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-slate-900">Weight values across iterations (convergence)</span>
        <div className="flex flex-wrap items-center gap-3">
          {nodes.slice(0, 8).map((n, idx) => (
            <span key={n} className="inline-flex items-center gap-1.5 font-mono text-slate-700">
              <svg width="14" height="4" aria-hidden="true">
                <line x1="0" y1="2" x2="14" y2="2" stroke={LINE_COLORS[idx % LINE_COLORS.length]} strokeWidth="2.5" />
              </svg>
              <span>{n}</span>
            </span>
          ))}
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto rounded-lg border border-slate-200 bg-slate-50/50"
        role="img"
        aria-label="Line chart of PageRank weights across iterations showing convergence"
      >
        {yTicks.map((t, i) => {
          const y = toY(t);
          return (
            <g key={i}>
              <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#E2E8F0" strokeWidth="1" />
              <text x={pad.left - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#64748B" fontFamily="JetBrains Mono, monospace">
                {t.toFixed(2)}
              </text>
            </g>
          );
        })}

        {xTicks.map((t) => (
          <text
            key={t}
            x={toX(t)}
            y={height - 10}
            textAnchor="middle"
            fontSize="10"
            fill="#64748B"
            fontFamily="JetBrains Mono, monospace"
          >
            {t}
          </text>
        ))}

        {/* Current step marker line */}
        <line
          x1={toX(activeIteration)}
          y1={pad.top}
          x2={toX(activeIteration)}
          y2={height - pad.bottom}
          stroke="#0F172A"
          strokeWidth="1.2"
          strokeDasharray="3 3"
        />

        {nodes.slice(0, 8).map((n, idx) => {
          const color = LINE_COLORS[idx % LINE_COLORS.length];
          const d = history
            .map((row, rIdx) => {
              const x = toX(row.iteration);
              const y = toY(row.weights[n]?.decimal ?? 0);
              return `${rIdx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
            })
            .join(' ');
          return <path key={n} d={d} fill="none" stroke={color} strokeWidth="2" />;
        })}
      </svg>
    </div>
  );
}

export function PageRankSection({ graphs, slide16, slide16Degrees }: PageRankSectionProps) {
  // Slide 16 bubble selection
  const [selectedSlide16, setSelectedSlide16] = useState<string>('C');

  // Simulator state
  const [presetId, setPresetId] = useState<string>('five_page');
  const [nodes, setNodes] = useState<string[]>(graphs.five_page.nodes);
  const [edges, setEdges] = useState<[string, string][]>(graphs.five_page.edges);
  const [iterationsInput, setIterationsInput] = useState<number>(5);
  const [result, setResult] = useState<PageRankResponse | null>(null);
  const [activeStep, setActiveStep] = useState<number>(1);
  const [selectedNode, setSelectedNode] = useState<string | null>('v1');
  const [displayFormat, setDisplayFormat] = useState<'fraction' | 'decimal'>('fraction');
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Quick custom edge / node editing
  const [newPage, setNewPage] = useState<string>('');
  const [fromPage, setFromPage] = useState<string>('v1');
  const [toPage, setToPage] = useState<string>('v4');

  // Query-independence proof input
  const [testQuery, setTestQuery] = useState<string>('machine learning');
  const [checkedQuery, setCheckedQuery] = useState<string | null>(null);

  const executePageRank = (
    targetNodes: string[],
    targetEdges: [string, string][],
    iters: number,
    untilConvergence: boolean
  ) => {
    setLoading(true);
    setError(null);
    setIsPlaying(false);
    runPageRankRequest({
      nodes: targetNodes,
      edges: targetEdges,
      iterations: iters,
      until_convergence: untilConvergence,
      max_iterations: 150,
    })
      .then((res) => {
        setResult(res);
        setActiveStep(untilConvergence ? res.history.length - 1 : Math.min(1, res.history.length - 1));
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to compute PageRank');
        setLoading(false);
      });
  };

  useEffect(() => {
    executePageRank(graphs.five_page.nodes, graphs.five_page.edges, 5, false);
  }, [graphs.five_page.nodes, graphs.five_page.edges]);

  useEffect(() => {
    if (!isPlaying || !result) return;
    const timer = window.setInterval(() => {
      setActiveStep((prev) => {
        if (prev >= result.history.length - 1) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 850);
    return () => window.clearInterval(timer);
  }, [isPlaying, result]);

  const handleSelectPreset = (id: string) => {
    const g = graphs[id];
    if (!g) return;
    setPresetId(id);
    const nextNodes = [...g.nodes];
    const nextEdges = g.edges.map((e) => [e[0], e[1]] as [string, string]);
    setNodes(nextNodes);
    setEdges(nextEdges);
    setSelectedNode(nextNodes[0] || null);
    setFromPage(nextNodes[0] || '');
    setToPage(nextNodes[1] || nextNodes[0] || '');
    const defaultIters = id === 'assignment' ? 3 : 5;
    setIterationsInput(defaultIters);
    executePageRank(nextNodes, nextEdges, defaultIters, false);
  };

  const handleAddPage = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = newPage.trim();
    if (!cleaned || nodes.includes(cleaned) || nodes.length >= 16) return;
    setPresetId('custom');
    const next = [...nodes, cleaned];
    setNodes(next);
    setToPage(cleaned);
    setNewPage('');
    executePageRank(next, edges, iterationsInput, false);
  };

  const handleAddLink = (e: React.FormEvent) => {
    e.preventDefault();
    if (!fromPage || !toPage || fromPage === toPage) return;
    if (edges.some(([u, v]) => u === fromPage && v === toPage)) return;
    setPresetId('custom');
    const next = [...edges, [fromPage, toPage] as [string, string]];
    setEdges(next);
    executePageRank(nodes, next, iterationsInput, false);
  };

  const handleRemoveLink = (u: string, v: string) => {
    setPresetId('custom');
    const next = edges.filter(([a, b]) => !(a === u && b === v));
    setEdges(next);
    executePageRank(nodes, next, iterationsInput, false);
  };

  // Slide 16 bubble styles
  const slide16ColorMap: Record<string, string> = {
    A: '#2563EB',
    B: '#DC2626',
    C: '#EA580C',
    D: '#16A34A',
    E: '#CA8A04',
    F: '#16A34A',
    unlinked: '#9333EA',
  };
  const slide16NodeStyles: Record<string, GraphNodeStyle> = {};
  slide16.nodes.forEach((n) => {
    const r = Math.round(13 + Math.sqrt(n.score) * 7.2);
    slide16NodeStyles[n.id] = {
      label: n.label,
      sublabel: String(n.score),
      fill: slide16ColorMap[n.group] || '#2563EB',
      radius: r,
    };
  });
  const selectedSlide16Info = slide16Degrees.find((d) => d.node === selectedSlide16);
  const selectedSlide16Node = slide16.nodes.find((n) => n.id === selectedSlide16);

  // Active iteration data
  const currentRecord = result?.history[activeStep] || null;
  const maxStep = result ? result.history.length - 1 : 0;

  const formatWeight = (w: { decimal: number; fraction: string | null } | undefined) => {
    if (!w) return '—';
    if (displayFormat === 'fraction' && w.fraction !== null) return w.fraction;
    return w.decimal.toFixed(4);
  };

  const simNodeStyles: Record<string, GraphNodeStyle> = {};
  if (currentRecord) {
    nodes.forEach((n, idx) => {
      const w = currentRecord.weights[n];
      const val = w?.decimal ?? 0;
      const radius = Math.round(17 + Math.min(val, 0.7) * 32);
      const slide18Colors: Record<string, string> = {
        v1: '#D97706',
        v2: '#DC2626',
        v3: '#2563EB',
        v4: '#0F766E',
        v5: '#7C3AED',
      };
      simNodeStyles[n] = {
        fill: presetId === 'five_page' ? slide18Colors[n] || '#1D4ED8' : LINE_COLORS[idx % LINE_COLORS.length],
        radius,
        sublabel: w
          ? displayFormat === 'fraction' && w.fraction && w.fraction.length <= 6
            ? w.fraction
            : w.decimal.toFixed(2)
          : undefined,
      };
    });
  }

  const simLayout = presetId !== 'custom' ? PRESET_LAYOUTS[presetId] : undefined;

  return (
    <div className="space-y-10">
      {/* Slide 17: Formula & Flowchart */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slides 14 &amp; 17 · Exact iterative update rule</p>
          <h2 className="text-xl font-bold text-slate-900">Computing PageRank by Iteration</h2>
          <p className="text-sm text-slate-600 mt-1">
            Query-independent link analysis: every page gets a score without any query.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
          <div className="lg:col-span-7 rounded-xl border-2 border-amber-500/80 bg-amber-50/30 p-6 space-y-4">
            <p className="text-sm text-slate-800">
              Initialize all PageRank weights to <span className="font-mono font-semibold text-slate-900">1 / n</span>
            </p>
            <p className="text-sm text-slate-800">Repeat:</p>
            <div className="py-2 text-center font-mono text-lg sm:text-xl font-semibold text-amber-800">
              w<sub className="text-xs">v</sub> = &Sigma;<sub className="text-xs">u &rarr; v</sub> (1 / d
              <sub className="text-xs">out</sub>(u)) &middot; w<sub className="text-xs">u</sub>
            </div>
            <p className="text-sm text-slate-800">
              Until the weights <strong className="text-slate-900">do not change (Convergence)</strong>.
            </p>
            <p className="text-xs italic text-slate-600 pt-1">
              This process converges: the values settle down.
            </p>
          </div>

          <div className="lg:col-span-5">
            <svg
              viewBox="0 0 320 260"
              className="w-full max-w-sm mx-auto h-auto"
              role="img"
              aria-label="PageRank iteration flowchart from start w equals 1 over n to converged"
            >
              <defs>
                <marker id="flow-arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto">
                  <path d="M 0 1.2 L 8.5 5 L 0 8.8 z" fill="#0F172A" />
                </marker>
              </defs>
              {/* Start */}
              <rect x="40" y="10" width="200" height="42" rx="8" fill="#1D4ED8" />
              <text x="140" y="36" textAnchor="middle" fill="#FFFFFF" fontSize="13" fontWeight="600">
                Start: w = 1/n
              </text>
              <line x1="140" y1="52" x2="140" y2="74" stroke="#0F172A" strokeWidth="2" markerEnd="url(#flow-arrow)" />

              {/* Update */}
              <rect x="40" y="78" width="200" height="42" rx="8" fill="#D97706" />
              <text x="140" y="104" textAnchor="middle" fill="#FFFFFF" fontSize="13" fontWeight="600">
                Update every weight
              </text>
              <line x1="140" y1="120" x2="140" y2="142" stroke="#0F172A" strokeWidth="2" markerEnd="url(#flow-arrow)" />

              {/* Still changing? */}
              <rect x="40" y="146" width="200" height="42" rx="8" fill="#7C3AED" />
              <text x="140" y="172" textAnchor="middle" fill="#FFFFFF" fontSize="13" fontWeight="600">
                Still changing?
              </text>

              {/* Yes loop */}
              <path
                d="M 240 167 L 284 167 L 284 99 L 246 99"
                fill="none"
                stroke="#0F172A"
                strokeWidth="2"
                markerEnd="url(#flow-arrow)"
              />
              <text x="292" y="137" fill="#0F172A" fontSize="12" fontWeight="600">yes</text>

              {/* No arrow */}
              <line x1="140" y1="188" x2="140" y2="206" stroke="#0F172A" strokeWidth="2" markerEnd="url(#flow-arrow)" />
              <text x="150" y="201" fill="#0F172A" fontSize="12" fontWeight="600">no</text>

              {/* Converged */}
              <rect x="40" y="210" width="200" height="42" rx="8" fill="#0F766E" />
              <text x="140" y="236" textAnchor="middle" fill="#FFFFFF" fontSize="13" fontWeight="600">
                Converged
              </text>
            </svg>
          </div>
        </div>
      </section>

      {/* Interactive Step-by-Step PageRank Simulator */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Interactive calculation · Powered by Python</p>
            <h2 className="text-xl font-bold text-slate-900">Step-by-Step PageRank Simulator</h2>
            <p className="text-xs text-slate-600 mt-1">
              Distributes each page&apos;s weight equally across its outgoing links and displays every iteration.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {SIM_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => handleSelectPreset(p.id)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  presetId === p.id
                    ? 'border-blue-700 bg-blue-50 text-blue-700'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Run controls */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-y border-slate-200 py-4">
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor="pr-iterations" className="text-xs font-medium text-slate-700">
              Iterations
            </label>
            <input
              id="pr-iterations"
              type="number"
              min={1}
              max={60}
              value={iterationsInput}
              onChange={(e) => setIterationsInput(Math.max(1, Math.min(60, Number(e.target.value) || 1)))}
              className="w-20 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900 tabular-nums focus:border-blue-600 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => executePageRank(nodes, edges, iterationsInput, false)}
              className="rounded-lg bg-blue-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Run PageRank
            </button>
            <button
              type="button"
              onClick={() => executePageRank(nodes, edges, iterationsInput, true)}
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Run Until Convergence
            </button>
          </div>

          <div className="inline-flex items-center gap-1 rounded-lg bg-slate-100 p-1" role="group" aria-label="Number format">
            <button
              type="button"
              onClick={() => setDisplayFormat('fraction')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer ${
                displayFormat === 'fraction' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
              }`}
            >
              Fractions
            </button>
            <button
              type="button"
              onClick={() => setDisplayFormat('decimal')}
              className={`rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer ${
                displayFormat === 'decimal' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
              }`}
            >
              Decimals
            </button>
          </div>
        </div>

        {error && (
          <p className="text-xs font-medium text-red-700" role="alert">
            {error}
          </p>
        )}

        {/* Two-zone stage: Graph + Step-by-step formulas */}
        {currentRecord && result && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="inline-flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    setIsPlaying(false);
                    setActiveStep(0);
                  }}
                  disabled={activeStep === 0}
                  aria-label="Reset to start"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setIsPlaying(false);
                    setActiveStep((s) => Math.max(0, s - 1));
                  }}
                  disabled={activeStep === 0}
                  aria-label="Previous iteration"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  disabled={activeStep >= maxStep && !isPlaying}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                >
                  {isPlaying ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
                  <span>{isPlaying ? 'Pause' : 'Play'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setIsPlaying(false);
                    setActiveStep((s) => Math.min(maxStep, s + 1));
                  }}
                  disabled={activeStep >= maxStep}
                  aria-label="Next iteration"
                  className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600 tabular-nums">
                <span className="font-semibold text-slate-900">
                  {currentRecord.label} of {maxStep}
                </span>
                <span>
                  Total:{' '}
                  <strong className="font-mono text-slate-900">
                    {currentRecord.total_fraction ?? currentRecord.total_decimal.toFixed(6)}
                  </strong>
                </span>
                {currentRecord.max_change !== null && (
                  <span>
                    Max change:{' '}
                    <strong className="font-mono text-slate-900">{currentRecord.max_change.toFixed(6)}</strong>
                  </span>
                )}
                {result.converged && (
                  <span className="font-semibold text-teal-700">
                    Converged at iteration {result.converged_at}
                  </span>
                )}
                {!result.converged && result.until_convergence && (
                  <span className="font-semibold text-amber-700">
                    Not yet converged within {result.iterations_run} iterations
                  </span>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
              <div className="lg:col-span-6 space-y-3">
                <DirectedGraphSvg
                  nodes={nodes}
                  edges={edges}
                  positions={simLayout?.positions}
                  edgeCurves={simLayout?.edgeCurves}
                  width={simLayout?.width ?? 480}
                  height={simLayout?.height ?? 320}
                  nodeStyles={simNodeStyles}
                  selectedNode={selectedNode}
                  onSelectNode={(n) => setSelectedNode((prev) => (prev === n ? null : n))}
                  showEdgeSharesForSelected
                  ariaLabel={`PageRank graph at ${currentRecord.label}`}
                />
                <p className="text-xs text-slate-500">
                  Click any page to display the fraction (1 / d<sub>out</sub>) carried along its connected links.
                </p>

                {/* Quick inline add page / add link */}
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 pt-2 border-t border-slate-100">
                  <form onSubmit={handleAddPage} className="flex items-center gap-1.5">
                    <input
                      type="text"
                      value={newPage}
                      onChange={(e) => setNewPage(e.target.value)}
                      placeholder="Add page (e.g. v6)"
                      maxLength={12}
                      aria-label="Add page to simulator graph"
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                    />
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Page</span>
                    </button>
                  </form>
                  <form onSubmit={handleAddLink} className="flex items-center gap-1.5">
                    <select
                      value={fromPage}
                      onChange={(e) => setFromPage(e.target.value)}
                      aria-label="New link source"
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900"
                    >
                      {nodes.map((n) => (
                        <option key={n} value={n}>{n}</option>
                      ))}
                    </select>
                    <span className="text-xs text-slate-500">→</span>
                    <select
                      value={toPage}
                      onChange={(e) => setToPage(e.target.value)}
                      aria-label="New link target"
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900"
                    >
                      {nodes.map((n) => (
                        <option key={n} value={n}>{n}</option>
                      ))}
                    </select>
                    <button
                      type="submit"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Link</span>
                    </button>
                  </form>
                </div>

                {edges.length > 0 && presetId === 'custom' && (
                  <div className="flex flex-wrap gap-1.5">
                    {edges.map(([u, v]) => (
                      <button
                        key={`${u}->${v}`}
                        type="button"
                        onClick={() => handleRemoveLink(u, v)}
                        className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-700 hover:border-red-300 hover:text-red-700 cursor-pointer"
                      >
                        {u} → {v} ×
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Calculation steps for active iteration */}
              <div className="lg:col-span-6 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  Calculation Steps — {currentRecord.label}
                </h3>
                <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 max-h-80 overflow-y-auto">
                  {currentRecord.steps.map((step) => (
                    <div
                      key={step.node}
                      onClick={() => setSelectedNode(step.node)}
                      className={`px-4 py-3 text-xs cursor-pointer transition-colors ${
                        selectedNode === step.node ? 'bg-blue-50/60' : 'hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-900">Page {step.node}</span>
                        <span className="font-mono text-slate-600 tabular-nums">
                          {step.result_fraction ? `${step.result_fraction} (${step.result_decimal.toFixed(4)})` : step.result_decimal.toFixed(6)}
                        </span>
                      </div>
                      <p className="font-mono text-slate-500 mt-1">{step.symbolic_formula}</p>
                      <p className="font-mono font-medium text-blue-800 mt-0.5 break-all">
                        {step.substituted_formula}
                      </p>
                    </div>
                  ))}
                </div>
                {loading && <p className="text-xs text-slate-500">Updating calculations...</p>}
              </div>
            </div>

            {/* Convergence chart */}
            <div className="border-t border-slate-200 pt-5">
              <ConvergenceChart nodes={nodes} history={result.history} activeIteration={activeStep} />
            </div>

            {/* Complete Iteration History Table */}
            <div className="space-y-2 border-t border-slate-200 pt-5">
              <h3 className="text-sm font-semibold text-slate-900">
                All Iterations ({result.history.length} rows — click a row to inspect)
              </h3>
              <div className="max-h-72 overflow-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="sticky top-0 bg-slate-900 text-white">
                    <tr>
                      <th className="px-3 py-2.5 font-semibold whitespace-nowrap">Step</th>
                      {nodes.map((n) => (
                        <th key={n} className="px-3 py-2.5 font-mono font-semibold text-right whitespace-nowrap">
                          {n}
                        </th>
                      ))}
                      <th className="px-3 py-2.5 font-semibold text-right whitespace-nowrap">Total</th>
                      <th className="px-3 py-2.5 font-semibold text-right whitespace-nowrap">Max change</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                    {result.history.map((row) => (
                      <tr
                        key={row.iteration}
                        onClick={() => {
                          setIsPlaying(false);
                          setActiveStep(row.iteration);
                        }}
                        className={`cursor-pointer transition-colors ${
                          activeStep === row.iteration ? 'bg-blue-50 font-semibold' : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="px-3 py-2 font-sans font-medium text-slate-900 whitespace-nowrap">
                          {row.label}
                        </td>
                        {nodes.map((n) => (
                          <td key={n} className="px-3 py-2 text-right text-slate-800 whitespace-nowrap">
                            {formatWeight(row.weights[n])}
                          </td>
                        ))}
                        <td className="px-3 py-2 text-right text-teal-800 whitespace-nowrap">
                          {displayFormat === 'fraction' && row.total_fraction
                            ? row.total_fraction
                            : row.total_decimal.toFixed(4)}
                        </td>
                        <td className="px-3 py-2 text-right text-slate-500 whitespace-nowrap">
                          {row.max_change === null ? '—' : row.max_change.toFixed(6)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-slate-500">
                When every page has at least one outgoing link, the total stays 1 after every step. Exact fractions switch
                to decimals automatically if denominators grow very large.
              </p>
            </div>

            {/* Query-Independence Check (Slide 14) */}
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Verify Query Independence (Slide 14)
                  </h3>
                  <p className="text-xs text-slate-600">
                    PageRank assigns one quality score per page from the web graph alone, with no specific query.
                  </p>
                </div>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    setCheckedQuery(testQuery.trim() || 'any query');
                  }}
                  className="flex items-center gap-2"
                >
                  <input
                    type="text"
                    value={testQuery}
                    onChange={(e) => setTestQuery(e.target.value)}
                    placeholder="Try any query..."
                    aria-label="Test search query for PageRank independence"
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    Test Query
                  </button>
                </form>
              </div>
              {checkedQuery && (
                <p className="text-xs text-slate-700 font-mono">
                  Query &ldquo;{checkedQuery}&rdquo; → PageRank order is still{' '}
                  <strong>
                    {result.final_ranking
                      .map((r) => `${r.node} (${r.fraction ?? r.decimal.toFixed(4)})`)
                      .join(' > ')}
                  </strong>
                  . No query changes the PageRank weights.
                </p>
              )}
            </div>
          </>
        )}
      </section>

      {/* Slide 16: Bubble PageRank Example */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slide 16 · Lecture illustration</p>
          <h2 className="text-xl font-bold text-slate-900">PageRank Example (Bubble Diagram)</h2>
          <p className="text-xs text-slate-600 mt-1">
            Displays the exact scores shown on Slide 16 to illustrate how a single link from an important page outweighs
            many links from small pages.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
          <div className="lg:col-span-7">
            <DirectedGraphSvg
              nodes={slide16.nodes.map((n) => n.id)}
              edges={slide16.edges}
              positions={PRESET_LAYOUTS.slide16_example.positions}
              width={PRESET_LAYOUTS.slide16_example.width}
              height={PRESET_LAYOUTS.slide16_example.height}
              nodeStyles={slide16NodeStyles}
              selectedNode={selectedSlide16}
              onSelectNode={setSelectedSlide16}
              ariaLabel="Slide 16 PageRank bubble diagram showing B at 38.4, C at 34.3, and E at 8.1"
            />
          </div>

          <div className="lg:col-span-5 space-y-5">
            <ul className="space-y-3 text-sm text-slate-700">
              {slide16.notes.map((note) => (
                <li key={note} className="leading-relaxed">
                  {note}
                </li>
              ))}
            </ul>

            {selectedSlide16Info && selectedSlide16Node && (
              <div className="border-t border-slate-200 pt-4 text-xs space-y-1.5">
                <p className="font-semibold text-slate-900">
                  Selected bubble:{' '}
                  <span className="font-mono">
                    {selectedSlide16Node.label || 'Unlinked page'} (score {selectedSlide16Node.score})
                  </span>
                </p>
                <p className="text-slate-600 tabular-nums">
                  In-degree: <strong className="font-mono text-teal-700">{selectedSlide16Info.in_degree}</strong> ·
                  Out-degree: <strong className="font-mono text-amber-700">{selectedSlide16Info.out_degree}</strong>
                </p>
                <p className="text-slate-500 font-mono">
                  Incoming from:{' '}
                  {selectedSlide16Info.incoming_from.length > 0
                    ? selectedSlide16Info.incoming_from
                        .map((id) => (id.startsWith('U') ? '1.6' : id))
                        .join(', ')
                    : 'None'}
                </p>
              </div>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
