import { CheckCircle2, Eye, EyeOff, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchExerciseSolution } from '../../api/linkAnalysisClient';
import type { EquilibriumResponse, LectureGraph, PageRankResponse } from '../../types/linkAnalysis';
import { DirectedGraphSvg, type GraphNodeStyle } from './DirectedGraphSvg';
import { PRESET_LAYOUTS } from './graphLayouts';

interface ExercisesSectionProps {
  graphs: Record<string, LectureGraph>;
  equilibrium: EquilibriumResponse;
  assignmentSolution: PageRankResponse;
}

type ExerciseTab = 'five_page' | 'eight_page' | 'convergence' | 'assignment';

const FIVE_PAGE_COLORS: Record<string, string> = {
  v1: '#D97706',
  v2: '#DC2626',
  v3: '#2563EB',
  v4: '#0F766E',
  v5: '#7C3AED',
};

export function ExercisesSection({
  graphs,
  equilibrium,
  assignmentSolution,
}: ExercisesSectionProps) {
  const [activeTab, setActiveTab] = useState<ExerciseTab>('five_page');
  const [format, setFormat] = useState<'fraction' | 'decimal'>('fraction');

  // Exercise 1: 5-page graph (Slides 18–19)
  const [fiveData, setFiveData] = useState<PageRankResponse | null>(null);
  const [fiveRevealIter2, setFiveRevealIter2] = useState<boolean>(false);

  // Exercise 2: 8-page graph (Slides 20–21)
  const [eightData, setEightData] = useState<PageRankResponse | null>(null);
  const [eightRevealedCount, setEightRevealedCount] = useState<number>(0);

  // Exercise 3: Slide 22 convergence equilibrium
  const [showEqUpdate, setShowEqUpdate] = useState<boolean>(false);

  // Exercise 4: Slide 23 assignment (3 iterations)
  const [assignmentVisibleStep, setAssignmentVisibleStep] = useState<number>(3);
  const [assignmentInspectStep, setAssignmentInspectStep] = useState<number>(3);
  const [selectedExNode, setSelectedExNode] = useState<string | null>(null);

  useEffect(() => {
    fetchExerciseSolution('five_page', 2, false).then(setFiveData).catch(() => undefined);
    fetchExerciseSolution('eight_page', 2, false).then(setEightData).catch(() => undefined);
  }, []);

  const fmt = (w: { decimal: number; fraction: string | null } | undefined) => {
    if (!w) return '—';
    if (format === 'fraction' && w.fraction !== null) return w.fraction;
    return w.decimal.toFixed(6);
  };

  // Node styles for Exercise 1
  const fiveNodeStyles: Record<string, GraphNodeStyle> = {};
  graphs.five_page.nodes.forEach((n) => {
    fiveNodeStyles[n] = { fill: FIVE_PAGE_COLORS[n] || '#1D4ED8', radius: 24 };
  });

  // Node styles for Exercise 2
  const eightNodeStyles: Record<string, GraphNodeStyle> = {};
  graphs.eight_page.nodes.forEach((n) => {
    eightNodeStyles[n] = { fill: '#FFFFFF', textColor: '#0F172A', stroke: '#0F172A', radius: 20 };
  });

  // Node styles for Exercise 3 (Slide 22 equilibrium values)
  const eqNodeStyles: Record<string, GraphNodeStyle> = {};
  equilibrium.comparisons.forEach((row) => {
    eqNodeStyles[row.node] = {
      fill: row.node === 'A' ? '#0F766E' : row.node === 'B' || row.node === 'C' ? '#1D4ED8' : '#334155',
      radius: 21,
      outerLabel: row.before_fraction,
    };
  });

  // Node styles for Exercise 4 (Slide 23 assignment)
  const assignRecord = assignmentSolution.history[assignmentInspectStep];
  const assignNodeStyles: Record<string, GraphNodeStyle> = {};
  const assignColors: Record<string, string> = {
    '0': '#1D4ED8',
    '1': '#D97706',
    '2': '#0F766E',
    '3': '#7C3AED',
  };
  graphs.assignment.nodes.forEach((n) => {
    const w = assignRecord?.weights[n];
    assignNodeStyles[n] = {
      fill: assignColors[n] || '#1D4ED8',
      radius: 25,
      sublabel: w ? (format === 'fraction' && w.fraction ? w.fraction : w.decimal.toFixed(2)) : undefined,
    };
  });

  return (
    <div className="space-y-6">
      {/* Exercise switcher + number format toggle */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Lecture exercises">
          {(
            [
              { id: 'five_page', label: '5-Page Example (Slides 18–19)' },
              { id: 'eight_page', label: '8-Page Example (Slides 20–21)' },
              { id: 'convergence', label: 'Convergence Check (Slide 22)' },
              { id: 'assignment', label: 'Final Assignment (Slide 23)' },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              onClick={() => {
                setActiveTab(tab.id);
                setSelectedExNode(null);
              }}
              className={`rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                activeTab === tab.id
                  ? 'border-blue-700 bg-blue-700 text-white'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="inline-flex items-center gap-1 self-start rounded-lg bg-slate-200/70 p-1" role="group" aria-label="Format">
          <button
            type="button"
            onClick={() => setFormat('fraction')}
            className={`rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer ${
              format === 'fraction' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
            }`}
          >
            Fractions
          </button>
          <button
            type="button"
            onClick={() => setFormat('decimal')}
            className={`rounded-md px-2.5 py-1 text-xs font-medium cursor-pointer ${
              format === 'decimal' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
            }`}
          >
            Decimals
          </button>
        </div>
      </div>

      {/* 1. 5-Page Worked Example (Slides 18–19) */}
      {activeTab === 'five_page' && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
          <div>
            <p className="text-xs font-medium text-slate-500">Slides 18–19 · Worked example</p>
            <h2 className="text-xl font-bold text-slate-900">Graph with 5 Pages (v1 – v5)</h2>
            <p className="text-sm text-slate-600 mt-1">
              Page 4 links to 3 pages, so each gets 1/3 of w4. The total stays 1 after every step.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
            <div className="lg:col-span-5">
              <DirectedGraphSvg
                nodes={graphs.five_page.nodes}
                edges={graphs.five_page.edges}
                positions={PRESET_LAYOUTS.five_page.positions}
                width={PRESET_LAYOUTS.five_page.width}
                height={PRESET_LAYOUTS.five_page.height}
                nodeStyles={fiveNodeStyles}
                selectedNode={selectedExNode}
                onSelectNode={(n) => setSelectedExNode((prev) => (prev === n ? null : n))}
                showEdgeSharesForSelected
                ariaLabel="5-page directed graph with nodes v1 to v5 from Slide 18"
              />
            </div>

            <div className="lg:col-span-7 space-y-5">
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-slate-900">Iteration 1 update rule (Slide 18)</h3>
                <ul className="space-y-1 font-mono text-xs text-slate-800">
                  <li>w1 = (1/3) &times; (1/5) + (1/2) &times; (1/5) = 1/6</li>
                  <li>w2 = (1/2) &times; (1/5) + 1/5 + (1/3) &times; (1/5) = 11/30</li>
                  <li>w3 = (1/2) &times; (1/5) + (1/3) &times; (1/5) = 1/6</li>
                  <li>w4 = (1/2) &times; (1/5) = 1/10</li>
                  <li>w5 = 1/5</li>
                </ul>
              </div>

              {fiveData && (
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="bg-slate-900 text-white">
                      <tr>
                        <th className="px-3 py-2.5 font-semibold">Step</th>
                        {fiveData.nodes.map((n) => (
                          <th key={n} className="px-3 py-2.5 font-mono text-right">{n.replace('v', 'w')}</th>
                        ))}
                        <th className="px-3 py-2.5 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                      {fiveData.history.map((row) => {
                        const hidden = row.iteration === 2 && !fiveRevealIter2 && fiveData.history.length === 3;
                        return (
                          <tr key={row.iteration} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-sans font-semibold text-slate-900">{row.label}</td>
                            {fiveData.nodes.map((n) => (
                              <td key={n} className="px-3 py-2 text-right text-slate-800">
                                {hidden ? '?' : fmt(row.weights[n])}
                              </td>
                            ))}
                            <td className="px-3 py-2 text-right text-teal-800">
                              {hidden ? '?' : row.total_fraction ?? row.total_decimal.toFixed(4)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setFiveRevealIter2((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-800 cursor-pointer"
                >
                  {fiveRevealIter2 ? <EyeOff className="h-3.5 w-3.5" aria-hidden="true" /> : <Eye className="h-3.5 w-3.5" aria-hidden="true" />}
                  <span>{fiveRevealIter2 ? 'Hide Iteration 2 (Slide 19)' : 'Reveal Iteration 2 Solution'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setFiveRevealIter2(true);
                    fetchExerciseSolution('five_page', 5, false).then(setFiveData).catch(() => undefined);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
                >
                  Show 5 Iterations
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setFiveRevealIter2(true);
                    fetchExerciseSolution('five_page', 2, true).then(setFiveData).catch(() => undefined);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
                >
                  Run Until Convergence
                </button>
              </div>

              {fiveRevealIter2 && fiveData && fiveData.history[2] && (
                <div className="border-t border-slate-200 pt-4 space-y-1.5">
                  <h3 className="text-sm font-semibold text-slate-900">Iteration 2 calculation steps (Slide 19)</h3>
                  <ul className="space-y-1 font-mono text-xs text-blue-800">
                    {fiveData.history[2].steps.map((s) => (
                      <li key={s.node}>{s.substituted_formula}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {/* 2. 8-Page Graph Example (Slides 20–21) */}
      {activeTab === 'eight_page' && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
          <div>
            <p className="text-xs font-medium text-slate-500">Slides 20–21 · PageRank on a bigger graph</p>
            <h2 className="text-xl font-bold text-slate-900">Graph with 8 Pages (A – H)</h2>
            <p className="text-sm text-slate-600 mt-1">
              Start: all 8 pages have PageRank 1/8. Think of it as a fluid: the total stays 1 and flows along the links.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
            <div className="lg:col-span-5">
              <DirectedGraphSvg
                nodes={graphs.eight_page.nodes}
                edges={graphs.eight_page.edges}
                positions={PRESET_LAYOUTS.eight_page.positions}
                edgeCurves={PRESET_LAYOUTS.eight_page.edgeCurves}
                width={PRESET_LAYOUTS.eight_page.width}
                height={PRESET_LAYOUTS.eight_page.height}
                nodeStyles={eightNodeStyles}
                selectedNode={selectedExNode}
                onSelectNode={(n) => setSelectedExNode((prev) => (prev === n ? null : n))}
                showEdgeSharesForSelected
                ariaLabel="8-page directed graph A through H from Slide 20"
              />
            </div>

            <div className="lg:col-span-7 space-y-5">
              <div className="rounded-lg bg-amber-600 px-5 py-4 text-white space-y-1">
                <p className="text-sm font-bold">Your turn (Slide 20)</p>
                <p className="text-sm font-semibold">After ONE update, what are WA, WB and WC?</p>
                <p className="text-xs text-amber-50">
                  Hint: A is linked from D, E, F, G, H. B and C are each linked only from A, which has 2 out-links.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setEightRevealedCount((c) => Math.max(1, c === 1 ? 2 : 1))}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-800 cursor-pointer"
                >
                  <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{eightRevealedCount === 0 ? 'Reveal Iteration 1 Solution' : 'Reveal Iterations 1 & 2'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setEightRevealedCount(0)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  Hide Answers
                </button>
                <button
                  type="button"
                  onClick={() => {
                    fetchExerciseSolution('eight_page', 2, true)
                      .then((res) => {
                        setEightData(res);
                        setEightRevealedCount(res.history.length);
                      })
                      .catch(() => undefined);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
                >
                  Run Until Convergence
                </button>
              </div>

              {eightRevealedCount >= 1 && (
                <div className="space-y-1 font-mono text-xs text-slate-800">
                  <p className="font-sans font-semibold text-slate-900 text-sm mb-1.5">
                    Solution: one update step (Slide 21)
                  </p>
                  <p>WA = (1/2)&middot;(1/8) (D) + (1/2)&middot;(1/8) (E) + 1/8 (F) + 1/8 (G) + 1/8 (H) = 4/8 = 1/2</p>
                  <p>WB = (1/2)&middot;(1/8) (from A) = 1/16</p>
                  <p>WC = (1/2)&middot;(1/8) (from A) = 1/16</p>
                </div>
              )}

              {eightData && (
                <div className="max-h-64 overflow-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="sticky top-0 bg-slate-900 text-white">
                      <tr>
                        <th className="px-3 py-2.5 font-semibold">Step</th>
                        {eightData.nodes.map((n) => (
                          <th key={n} className="px-2.5 py-2.5 font-mono text-right">{n}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                      {eightData.history.map((row) => {
                        const hidden = row.iteration > 0 && row.iteration > eightRevealedCount;
                        return (
                          <tr key={row.iteration} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-sans font-semibold text-slate-900 whitespace-nowrap">
                              {row.label}
                            </td>
                            {eightData.nodes.map((n) => (
                              <td key={n} className="px-2.5 py-2 text-right text-slate-800 whitespace-nowrap">
                                {hidden ? '?' : fmt(row.weights[n])}
                              </td>
                            ))}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {/* 3. Convergence Example (Slide 22) */}
      {activeTab === 'convergence' && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
          <div>
            <p className="text-xs font-medium text-slate-500">Slide 22 · Equilibrium test</p>
            <h2 className="text-xl font-bold text-slate-900">Convergence: When Do We Stop?</h2>
          </div>

          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
            <div className="lg:col-span-5">
              <DirectedGraphSvg
                nodes={equilibrium.graph.nodes}
                edges={equilibrium.graph.edges}
                positions={PRESET_LAYOUTS.eight_page.positions}
                edgeCurves={PRESET_LAYOUTS.eight_page.edgeCurves}
                width={PRESET_LAYOUTS.eight_page.width}
                height={PRESET_LAYOUTS.eight_page.height}
                nodeStyles={eqNodeStyles}
                selectedNode={selectedExNode}
                onSelectNode={(n) => setSelectedExNode((prev) => (prev === n ? null : n))}
                showEdgeSharesForSelected
                ariaLabel="8-page graph labeled with converged weights 4/13, 2/13, and 1/13"
              />
            </div>

            <div className="lg:col-span-7 space-y-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="rounded-lg border border-teal-200 bg-teal-50/40 p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-teal-800 font-semibold text-sm">
                    <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>1. The values sum to 1</span>
                  </div>
                  <p className="font-mono text-xs text-slate-800">{equilibrium.sum_expression}</p>
                  <p className="text-xs font-medium text-teal-800">
                    Verified: {equilibrium.sums_to_one ? 'Passed (Total = 1)' : 'Failed'}
                  </p>
                </div>

                <div className="rounded-lg border border-blue-200 bg-blue-50/40 p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-blue-800 font-semibold text-sm">
                    <RefreshCw className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>2. One more update changes nothing</span>
                  </div>
                  <p className="text-xs text-slate-700">The same values come back.</p>
                  <p className="text-xs font-medium text-blue-800">
                    {showEqUpdate
                      ? equilibrium.all_unchanged
                        ? 'Verified: Every page is unchanged'
                        : 'Values changed'
                      : 'Click below to run one update'}
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setShowEqUpdate((prev) => !prev)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800 cursor-pointer"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{showEqUpdate ? 'Hide Update Check' : 'Apply One More Update'}</span>
              </button>

              {showEqUpdate && (
                <div className="overflow-x-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-semibold">Page</th>
                        <th className="px-3 py-2 font-semibold text-right">Before</th>
                        <th className="px-3 py-2 font-semibold">One Update Step</th>
                        <th className="px-3 py-2 font-semibold text-right">After</th>
                        <th className="px-3 py-2 font-semibold text-right">Result</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                      {equilibrium.comparisons.map((row) => (
                        <tr key={row.node}>
                          <td className="px-3 py-2 font-semibold text-slate-900">{row.node}</td>
                          <td className="px-3 py-2 text-right">{row.before_fraction}</td>
                          <td className="px-3 py-2 text-slate-600">{row.substituted_formula}</td>
                          <td className="px-3 py-2 text-right font-semibold text-slate-900">
                            {row.after_fraction}
                          </td>
                          <td className="px-3 py-2 font-sans text-right font-semibold text-teal-700">
                            {row.unchanged ? 'Unchanged' : 'Changed'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {/* 4. Final Assignment (Slide 23) */}
      {activeTab === 'assignment' && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
          <div className="rounded-lg bg-slate-900 px-5 py-4 text-white space-y-2">
            <p className="text-xs font-medium text-amber-300">Slide 23 · Assignment</p>
            <p className="text-base font-semibold">
              A graph of 4 pages, 8 links as follows: apply PageRank for 3 iterations:
            </p>
            <p className="font-mono text-sm tracking-wide text-slate-200">
              0 1 &nbsp;&middot;&nbsp; 0 2 &nbsp;&middot;&nbsp; 0 3 &nbsp;&middot;&nbsp; 1 2 &nbsp;&middot;&nbsp; 1 3
              &nbsp;&middot;&nbsp; 2 0 &nbsp;&middot;&nbsp; 3 0 &nbsp;&middot;&nbsp; 3 2
            </p>
          </div>

          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
            <div className="lg:col-span-5 space-y-3">
              <DirectedGraphSvg
                nodes={graphs.assignment.nodes}
                edges={graphs.assignment.edges}
                positions={PRESET_LAYOUTS.assignment.positions}
                width={PRESET_LAYOUTS.assignment.width}
                height={PRESET_LAYOUTS.assignment.height}
                nodeStyles={assignNodeStyles}
                selectedNode={selectedExNode}
                onSelectNode={(n) => setSelectedExNode((prev) => (prev === n ? null : n))}
                showEdgeSharesForSelected
                ariaLabel="Assignment directed graph of 4 pages 0, 1, 2, 3 and 8 directed links"
              />
              <div className="text-xs text-slate-600 space-y-1">
                <p className="font-semibold text-slate-900">
                  Showing weights at: {assignRecord?.label}
                </p>
                <p className="font-mono tabular-nums">
                  d<sub>out</sub>(0) = 3 &middot; d<sub>out</sub>(1) = 2 &middot; d<sub>out</sub>(2) = 1 &middot; d
                  <sub>out</sub>(3) = 2
                </p>
                <p className="text-slate-500">
                  Bidirectional links (0 &harr; 2 and 0 &harr; 3) are drawn as two separate curved arrows.
                </p>
              </div>
            </div>

            <div className="lg:col-span-7 space-y-5">
              {/* Step reveal controls */}
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setAssignmentVisibleStep(0);
                    setAssignmentInspectStep(0);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  Start Only
                </button>
                <button
                  type="button"
                  disabled={assignmentVisibleStep >= 3}
                  onClick={() => {
                    const next = Math.min(3, assignmentVisibleStep + 1);
                    setAssignmentVisibleStep(next);
                    setAssignmentInspectStep(next);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                >
                  Reveal Next Iteration
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAssignmentVisibleStep(3);
                    setAssignmentInspectStep(3);
                  }}
                  className="rounded-lg bg-blue-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-800 cursor-pointer"
                >
                  Show All 3 Iterations
                </button>
              </div>

              {/* Exact 3-iteration summary table */}
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs sm:text-sm border-collapse">
                  <thead className="bg-slate-900 text-white text-xs">
                    <tr>
                      <th className="px-3.5 py-2.5 font-semibold">Step</th>
                      {assignmentSolution.nodes.map((n) => (
                        <th key={n} className="px-3.5 py-2.5 font-mono text-right">w({n})</th>
                      ))}
                      <th className="px-3.5 py-2.5 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                    {assignmentSolution.history.map((row) => {
                      const hidden = row.iteration > assignmentVisibleStep;
                      return (
                        <tr
                          key={row.iteration}
                          onClick={() => {
                            if (!hidden) setAssignmentInspectStep(row.iteration);
                          }}
                          className={`${hidden ? 'opacity-50' : 'cursor-pointer hover:bg-slate-50'} ${
                            !hidden && assignmentInspectStep === row.iteration ? 'bg-blue-50 font-semibold' : ''
                          }`}
                        >
                          <td className="px-3.5 py-2.5 font-sans font-semibold text-slate-900">{row.label}</td>
                          {assignmentSolution.nodes.map((n) => (
                            <td key={n} className="px-3.5 py-2.5 text-right text-slate-800">
                              {hidden ? '?' : fmt(row.weights[n])}
                            </td>
                          ))}
                          <td className="px-3.5 py-2.5 text-right text-teal-800">
                            {hidden ? '?' : row.total_fraction ?? row.total_decimal.toFixed(4)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Step-by-step arithmetic for each revealed iteration */}
              <div className="space-y-4">
                {assignmentSolution.history
                  .filter((row) => row.iteration > 0 && row.iteration <= assignmentVisibleStep)
                  .map((row) => (
                    <div key={row.iteration} className="border-t border-slate-200 pt-3 space-y-1.5">
                      <h3 className="text-sm font-semibold text-slate-900">{row.label}</h3>
                      <ul className="space-y-1 font-mono text-xs text-slate-800">
                        {row.steps.map((s) => (
                          <li key={s.node}>
                            <span className="text-slate-500">{s.symbolic_formula}</span>
                            <span className="mx-2 text-slate-400">&rarr;</span>
                            <span className="font-semibold text-blue-800">{s.substituted_formula}</span>
                            <span className="ml-2 text-slate-500">({s.result_decimal.toFixed(6)})</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
              </div>

              {assignmentVisibleStep === 3 && (
                <div className="border-t border-slate-200 pt-4 text-xs text-slate-700 space-y-1">
                  <p className="font-semibold text-slate-900">Ranking after 3 iterations:</p>
                  <p className="font-mono tabular-nums">
                    {assignmentSolution.final_ranking
                      .map((r) => `#${r.rank} Page ${r.node} (${r.fraction}, ${r.decimal.toFixed(4)})`)
                      .join(' · ')}
                  </p>
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
