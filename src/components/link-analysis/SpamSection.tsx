import { ArrowRight, Eye, Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchSpamDemo } from '../../api/linkAnalysisClient';
import type { LinkFarmResponse, TermSpamResponse } from '../../types/linkAnalysis';
import { DirectedGraphSvg, type GraphNodeStyle } from './DirectedGraphSvg';
import { computeStarLayout } from './graphLayouts';

interface SpamSectionProps {
  initialLinkFarm: LinkFarmResponse;
  initialTermSpam: TermSpamResponse;
}

export function SpamSection({ initialLinkFarm, initialTermSpam }: SpamSectionProps) {
  const [farmSize, setFarmSize] = useState<number>(initialLinkFarm.num_spam_pages);
  const [linkFarm, setLinkFarm] = useState<LinkFarmResponse>(initialLinkFarm);

  const [spamWord, setSpamWord] = useState<string>(initialTermSpam.word);
  const [repeatCount, setRepeatCount] = useState<number>(initialTermSpam.repeat_count);
  const [termSpam, setTermSpam] = useState<TermSpamResponse>(initialTermSpam);
  const [viewMode, setViewMode] = useState<'visitor' | 'engine'>('engine');
  const [technique, setTechnique] = useState<'repeat' | 'copy'>('repeat');

  useEffect(() => {
    const timer = window.setTimeout(() => {
      fetchSpamDemo(farmSize, spamWord, repeatCount)
        .then((res) => {
          setLinkFarm(res.link_farm);
          setTermSpam(res.term_spam);
        })
        .catch(() => {
          // Keep last valid snapshot on error
        });
    }, 120);
    return () => window.clearTimeout(timer);
  }, [farmSize, spamWord, repeatCount]);

  const spamOuter = linkFarm.nodes.filter((n) => n !== 'Target');
  const farmPositions = computeStarLayout('Target', spamOuter, 420, 300);
  const farmNodeStyles: Record<string, GraphNodeStyle> = {
    Target: { fill: '#D97706', radius: 34, label: 'Target' },
  };
  spamOuter.forEach((n) => {
    farmNodeStyles[n] = { fill: '#DC2626', radius: spamOuter.length > 10 ? 11 : 14, label: '' };
  });

  return (
    <div className="space-y-10">
      {/* Slide 10: Link Spam & Link Farm */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slide 10 · Fake link structures</p>
          <h2 className="text-xl font-bold text-slate-900">Link Spam</h2>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-center">
          <div className="lg:col-span-5 space-y-5">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">What is it?</h3>
              <p className="text-sm text-slate-600 mt-1">
                Building link structures that <span className="font-semibold text-red-700">artificially</span> boost the
                PageRank of one page.
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Goal</h3>
              <p className="text-sm text-slate-600 mt-1">
                Get many external backlinks, so{' '}
                <span className="font-semibold text-red-700">
                  search engines think the page is popular and authoritative
                </span>
                .
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Why it hurts</h3>
              <p className="text-sm text-slate-600 mt-1">Pages look important without earning it.</p>
            </div>

            <div className="border-t border-slate-200 pt-4 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <label htmlFor="link-farm-slider" className="font-semibold text-slate-900">
                  Number of link farm pages
                </label>
                <span className="font-mono font-semibold text-red-700 tabular-nums">
                  {farmSize} pages
                </span>
              </div>
              <input
                id="link-farm-slider"
                type="range"
                min={1}
                max={16}
                value={farmSize}
                onChange={(e) => setFarmSize(Number(e.target.value))}
                className="w-full accent-red-600 cursor-pointer"
              />
              <p className="text-xs text-slate-600">{linkFarm.summary}</p>
            </div>
          </div>

          <div className="lg:col-span-7 space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-600">
              <span className="font-semibold text-slate-900">A &ldquo;link farm&rdquo;</span>
              <span className="font-mono tabular-nums">
                Target in-degree = <strong className="text-red-700">{linkFarm.target_in_degree}</strong>
              </span>
            </div>
            <DirectedGraphSvg
              nodes={linkFarm.nodes}
              edges={linkFarm.edges}
              positions={farmPositions}
              width={420}
              height={300}
              nodeStyles={farmNodeStyles}
              defaultEdgeColor="#DC2626"
              highlightMode="none"
              ariaLabel={`Link farm diagram with ${linkFarm.num_spam_pages} red pages pointing to Target`}
            />
          </div>
        </div>
      </section>

      {/* Slide 11: Term Spam */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Slide 11 · Fake and hidden words</p>
            <h2 className="text-xl font-bold text-slate-900">Term Spam</h2>
            <p className="text-sm text-slate-600 mt-1">
              Manipulating the words on a page so a search engine wrongly thinks it is very relevant to a topic.
            </p>
          </div>

          <div className="inline-flex items-center gap-1 rounded-lg bg-slate-100 p-1" role="group" aria-label="Switch perspective">
            <button
              type="button"
              onClick={() => setViewMode('visitor')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                viewMode === 'visitor' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Visitor View</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode('engine')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                viewMode === 'engine' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Search className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Search Engine View</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 items-start">
          <div className="lg:col-span-5 space-y-4">
            <button
              type="button"
              onClick={() => setTechnique('repeat')}
              className={`w-full text-left rounded-lg border p-4 transition-colors cursor-pointer ${
                technique === 'repeat'
                  ? 'border-red-300 bg-red-50/40'
                  : 'border-slate-200 bg-white hover:bg-slate-50'
              }`}
            >
              <p className="text-sm font-semibold text-slate-900">1. Repeat a word</p>
              <p className="text-xs text-slate-600 mt-1 leading-relaxed">
                Write &ldquo;movie&rdquo; 1,000 times and set the text color to the background color, so only search
                engines see it.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setTechnique('copy')}
              className={`w-full text-left rounded-lg border p-4 transition-colors cursor-pointer ${
                technique === 'copy'
                  ? 'border-red-300 bg-red-50/40'
                  : 'border-slate-200 bg-white hover:bg-slate-50'
              }`}
            >
              <p className="text-sm font-semibold text-slate-900">2. Copy the top result&apos;s contents</p>
              <p className="text-xs text-slate-600 mt-1 leading-relaxed">
                Search &ldquo;movie&rdquo;, copy the #1 page into your page, and make the copy invisible.
              </p>
            </button>

            {technique === 'repeat' && (
              <div className="border-t border-slate-200 pt-4 space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="spam-word-input" className="block text-xs font-medium text-slate-700 mb-1">
                      Repeated word
                    </label>
                    <input
                      id="spam-word-input"
                      type="text"
                      value={spamWord}
                      onChange={(e) => setSpamWord(e.target.value)}
                      maxLength={24}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label htmlFor="spam-repeat-input" className="block text-xs font-medium text-slate-700 mb-1">
                      Repetitions (1–5000)
                    </label>
                    <input
                      id="spam-repeat-input"
                      type="number"
                      min={1}
                      max={5000}
                      value={repeatCount}
                      onChange={(e) => setRepeatCount(Math.max(1, Math.min(5000, Number(e.target.value) || 1)))}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-mono text-xs text-slate-900 tabular-nums focus:border-blue-600 focus:outline-none"
                    />
                  </div>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-slate-500">Quick values:</span>
                  {[10, 100, 1000].map((val) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setRepeatCount(val)}
                      className="rounded border border-slate-200 px-2 py-0.5 font-mono text-slate-700 hover:bg-slate-50 cursor-pointer"
                    >
                      {val}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="lg:col-span-7 space-y-4">
            {/* Simulated web page matching Slide 11 */}
            <div className="rounded-xl border border-slate-300 bg-white overflow-hidden">
              <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-2 text-xs text-slate-500">
                <span className="font-mono">example-page</span>
                <span className="font-medium text-slate-700">
                  {viewMode === 'visitor' ? 'What a human visitor sees' : 'What a search engine reads'}
                </span>
              </div>
              <div className="p-5 space-y-4 bg-white">
                <h3 className="text-base font-bold text-slate-900">Homepage Notice</h3>
                <p className="text-sm text-slate-700">{termSpam.visible_text}</p>

                <div
                  className={`rounded-lg border-2 border-dashed p-4 transition-colors ${
                    viewMode === 'engine'
                      ? 'border-red-400 bg-red-50/50'
                      : 'border-slate-200 bg-white'
                  }`}
                >
                  {technique === 'repeat' ? (
                    <p
                      className={`font-mono text-xs leading-relaxed break-words select-all ${
                        viewMode === 'engine' ? 'text-red-700' : 'text-white'
                      }`}
                    >
                      {termSpam.preview_tokens.join(' ')}
                      {termSpam.repeat_count > termSpam.preview_tokens.length
                        ? ` … (${termSpam.repeat_count.toLocaleString()} times total)`
                        : ''}
                    </p>
                  ) : (
                    <p
                      className={`text-xs leading-relaxed select-all ${
                        viewMode === 'engine' ? 'text-red-700' : 'text-white'
                      }`}
                    >
                      [Invisible copied contents of the #1 search result for &ldquo;{termSpam.word}&rdquo; pasted here so
                      the page appears identical in text to the top result without showing anything to visitors.]
                    </p>
                  )}
                </div>

                <p className="text-xs font-medium text-red-700">
                  Hidden text: same color as the background
                </p>
              </div>
            </div>

            {technique === 'repeat' && (
              <div className="grid grid-cols-3 gap-4 border-t border-slate-200 pt-4 text-xs tabular-nums">
                <div>
                  <div className="text-slate-500">Visible &ldquo;{termSpam.word}&rdquo;</div>
                  <div className="font-mono text-base font-semibold text-slate-900 mt-0.5">
                    {termSpam.visible_matches}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Hidden &ldquo;{termSpam.word}&rdquo;</div>
                  <div className="font-mono text-base font-semibold text-red-700 mt-0.5">
                    {termSpam.hidden_matches.toLocaleString()}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Search engine sees</div>
                  <div className="font-mono text-base font-semibold text-slate-900 mt-0.5">
                    {termSpam.search_engine_matches.toLocaleString()}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Slide 12: Google's solution to spam */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slide 12 · Resistance to manipulation</p>
          <h2 className="text-xl font-bold text-slate-900">Google&apos;s Solution to Spam</h2>
        </div>

        <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center">
          <div className="flex-1 rounded-lg bg-red-600 px-5 py-6 text-center text-white">
            <p className="text-lg font-bold">Spam tricks</p>
            <p className="text-xs text-red-100 mt-1">Fake words and fake links</p>
          </div>
          <ArrowRight className="h-5 w-5 text-slate-400 self-center rotate-90 md:rotate-0 shrink-0" aria-hidden="true" />
          <div className="flex-1 rounded-lg bg-amber-600 px-5 py-6 text-center text-white">
            <p className="text-lg font-bold">PageRank</p>
            <p className="text-xs text-amber-50 mt-1">Importance from the link structure</p>
          </div>
          <ArrowRight className="h-5 w-5 text-slate-400 self-center rotate-90 md:rotate-0 shrink-0" aria-hidden="true" />
          <div className="flex-1 rounded-lg bg-teal-700 px-5 py-6 text-center text-white">
            <p className="text-lg font-bold">Trusted ranking</p>
            <p className="text-xs text-teal-50 mt-1">Harder to fool</p>
          </div>
        </div>

        <p className="rounded-lg bg-slate-50 border border-slate-200 px-5 py-4 text-sm text-slate-700 leading-relaxed">
          <strong className="text-slate-900">PageRank</strong> measures the importance of web pages using link analysis.
          To rank high you need links from pages that are already important, which is much harder to fake than adding
          words.
        </p>
      </section>
    </div>
  );
}
