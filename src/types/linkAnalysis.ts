export interface NodeDegreeInfo {
  node: string;
  in_degree: number;
  out_degree: number;
  incoming_from: string[];
  outgoing_to: string[];
}

export interface LectureGraph {
  id: string;
  title: string;
  slide: number;
  description: string;
  nodes: string[];
  edges: [string, string][];
  hubs?: string[];
  authorities?: string[];
  degrees?: NodeDegreeInfo[];
}

export interface Slide16Node {
  id: string;
  label: string;
  score: number;
  group: string;
}

export interface Slide16Example {
  title: string;
  slide: number;
  nodes: Slide16Node[];
  edges: [string, string][];
  notes: string[];
}

export interface PageRankTermDetail {
  from: string;
  out_degree: number;
  share: string;
  prev_decimal: number;
  prev_fraction: string | null;
  contribution_decimal: number;
  contribution_fraction: string | null;
}

export interface PageRankNodeStep {
  node: string;
  symbolic_formula: string;
  substituted_formula: string;
  terms: PageRankTermDetail[];
  result_decimal: number;
  result_fraction: string | null;
}

export interface PageRankWeightValue {
  decimal: number;
  fraction: string | null;
}

export interface PageRankIterationRecord {
  iteration: number;
  label: string;
  weights: Record<string, PageRankWeightValue>;
  total_decimal: number;
  total_fraction: string | null;
  max_change: number | null;
  converged: boolean;
  steps: PageRankNodeStep[];
}

export interface PageRankRankedNode {
  rank: number;
  node: string;
  decimal: number;
  fraction: string | null;
  in_degree: number;
  out_degree: number;
}

export interface PageRankResponse {
  nodes: string[];
  edges: [string, string][];
  num_pages: number;
  num_links: number;
  formula: string;
  initial_formula: string;
  iterations_run: number;
  until_convergence: boolean;
  tolerance: number;
  converged: boolean;
  converged_at: number | null;
  degrees: NodeDegreeInfo[];
  history: PageRankIterationRecord[];
  final_ranking: PageRankRankedNode[];
  graph?: LectureGraph;
}

export interface EquilibriumComparisonRow {
  node: string;
  before_fraction: string;
  before_decimal: number;
  after_fraction: string | null;
  after_decimal: number;
  unchanged: boolean;
  substituted_formula: string;
}

export interface EquilibriumResponse {
  graph: LectureGraph;
  sums_to_one: boolean;
  sum_expression: string;
  total_fraction: string;
  all_unchanged: boolean;
  comparisons: EquilibriumComparisonRow[];
}

export interface HitsNodeScore {
  node: string;
  authority_score: number;
  hub_score: number;
  incoming_from: string[];
  outgoing_to: string[];
  role: 'Authority' | 'Hub' | 'Hub & Authority' | 'Isolated';
}

export interface HitsResponse {
  nodes: string[];
  edges: [string, string][];
  scores: HitsNodeScore[];
  ranked_by_authority: string[];
  ranked_by_hub: string[];
  note: string;
}

export interface LinkFarmResponse {
  num_spam_pages: number;
  nodes: string[];
  edges: [string, string][];
  target_in_degree: number;
  summary: string;
}

export interface TermSpamResponse {
  word: string;
  repeat_count: number;
  visible_text: string;
  visible_word_count: number;
  visible_matches: number;
  hidden_matches: number;
  search_engine_matches: number;
  preview_tokens: string[];
}

export interface SpamDemoResponse {
  link_farm: LinkFarmResponse;
  term_spam: TermSpamResponse;
}

export interface CombinedRankingRow {
  node: string;
  course_id: string;
  title: string;
  provider: string;
  category: string;
  tfidf_score: number;
  pagerank_score: number;
  combined_score: number;
  tfidf_rank: number;
  pagerank_rank: number;
  combined_rank: number;
  rank_shift: number;
}

export interface CombineTfidfResponse {
  query: string;
  graph: LectureGraph;
  pagerank_all_nodes: PageRankRankedNode[];
  pagerank_iterations: number;
  pagerank_converged: boolean;
  total_tfidf_matches: number;
  ranked_results: CombinedRankingRow[];
  hits_subset: HitsResponse;
  combination_note: string;
  mapping_note: string;
}

export interface AnalyzeGraphResponse {
  nodes: string[];
  edges: [string, string][];
  degrees: NodeDegreeInfo[];
  hits: HitsResponse;
}

export interface LinkAnalysisOverview {
  graphs: Record<string, LectureGraph>;
  slide16_example: Slide16Example;
  slide16_degrees: NodeDegreeInfo[];
  bipartite_hits: HitsResponse;
  default_link_farm: LinkFarmResponse;
  default_term_spam: TermSpamResponse;
  equilibrium: EquilibriumResponse;
  assignment_solution: PageRankResponse;
}
