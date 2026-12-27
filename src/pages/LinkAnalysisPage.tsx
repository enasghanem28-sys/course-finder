import { useEffect, useState } from 'react';
import { fetchLinkAnalysisOverview } from '../api/linkAnalysisClient';
import { AuthoritiesHubsHitsSection } from '../components/link-analysis/AuthoritiesHubsHitsSection';
import { ExercisesSection } from '../components/link-analysis/ExercisesSection';
import { LinkBasicsSection } from '../components/link-analysis/LinkBasicsSection';
import { PageRankSection } from '../components/link-analysis/PageRankSection';
import { RankingComparisonSection } from '../components/link-analysis/RankingComparisonSection';
import { SpamSection } from '../components/link-analysis/SpamSection';
import type { LinkAnalysisOverview } from '../types/linkAnalysis';

interface LinkAnalysisPageProps {
  onViewCourse: (courseId: string) => void;
}

type SectionTab = 'basics' | 'hits' | 'spam' | 'pagerank' | 'comparison' | 'exercises';

const SECTION_TABS: Array<{ id: SectionTab; label: string }> = [
  { id: 'basics', label: 'Basics & Links' },
  { id: 'hits', label: 'Authorities, Hubs & HITS' },
  { id: 'spam', label: 'Link & Term Spam' },
  { id: 'pagerank', label: 'PageRank' },
  { id: 'comparison', label: 'Ranking Comparison' },
  { id: 'exercises', label: 'Lecture Exercises' },
];

export function LinkAnalysisPage({ onViewCourse }: LinkAnalysisPageProps) {
  const [activeTab, setActiveTab] = useState<SectionTab>('basics');
  const [overview, setOverview] = useState<LinkAnalysisOverview | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    fetchLinkAnalysisOverview()
      .then((res) => {
        if (mounted) {
          setOverview(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'Failed to load Link Analysis data');
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 space-y-8">
      {/* Page Intro */}
      <section className="max-w-3xl space-y-2.5">
        <p className="text-xs font-medium text-slate-500">
          Lecture 9 · PageRank &amp; HITS
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Link Analysis
        </h1>
        <p className="text-base text-slate-600 leading-relaxed">
          Interactive demonstrations of how search engines decide which pages matter, using the exact concepts,
          formulas, examples, and exercises from Lecture 9.
        </p>
      </section>

      {/* Section Navigation Tabs */}
      <div className="border-b border-slate-200 overflow-x-auto">
        <nav className="flex items-center gap-1 min-w-max pb-px" aria-label="Link analysis topics" role="tablist">
          {SECTION_TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab.id)}
                className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 ${
                  active
                    ? 'border-blue-700 text-blue-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Content */}
      {loading && (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
          Loading Link Analysis graphs and lecture calculations...
        </div>
      )}

      {!loading && error && (
        <div className="rounded-xl border border-red-200 bg-white p-8 space-y-3" role="alert">
          <p className="text-sm font-semibold text-red-700">Unable to load Link Analysis data</p>
          <p className="text-xs text-slate-600">{error}</p>
        </div>
      )}

      {!loading && overview && (
        <div>
          {activeTab === 'basics' && <LinkBasicsSection graphs={overview.graphs} />}
          {activeTab === 'hits' && (
            <AuthoritiesHubsHitsSection
              graphs={overview.graphs}
              initialBipartiteHits={overview.bipartite_hits}
            />
          )}
          {activeTab === 'spam' && (
            <SpamSection
              initialLinkFarm={overview.default_link_farm}
              initialTermSpam={overview.default_term_spam}
            />
          )}
          {activeTab === 'pagerank' && (
            <PageRankSection
              graphs={overview.graphs}
              slide16={overview.slide16_example}
              slide16Degrees={overview.slide16_degrees}
            />
          )}
          {activeTab === 'comparison' && <RankingComparisonSection onViewCourse={onViewCourse} />}
          {activeTab === 'exercises' && (
            <ExercisesSection
              graphs={overview.graphs}
              equilibrium={overview.equilibrium}
              assignmentSolution={overview.assignment_solution}
            />
          )}
        </div>
      )}
    </div>
  );
}
