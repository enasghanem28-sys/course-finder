export type RankingModel =
  | 'hybrid'
  | 'semantic'
  | 'bm25'
  | 'cosine'
  | 'vsm'
  | 'tfidf'
  | 'boolean';

export type EvalModelKey = RankingModel | 'hybrid_linear';

export interface ContentBlock {
  type: 'heading' | 'paragraph' | 'list' | 'table' | 'code' | 'link';
  level?: number;
  text?: string;
  ordered?: boolean;
  items?: string[];
  rows?: string[][];
  href?: string;
}

export interface SyllabusModule {
  module?: number;
  title: string;
  description?: string;
}

export interface CourseTranscript {
  video_id: string;
  lesson_title: string;
  language: string;
  format: 'vtt' | 'srt' | 'html';
  source_url: string;
  text: string;
  cues_count: number;
}

export interface CourseVideo {
  id: string;
  title: string;
  lesson_title: string;
  module_title: string;
  embed_url: string;
  direct_url: string;
  source_page_url: string;
  thumbnail_url?: string;
  provider: 'youtube' | 'vimeo' | 'html5';
  is_playable: boolean;
  has_transcript: boolean;
  transcript_language?: string;
  duration?: string;
  access_status: string;
}

export interface CourseLesson {
  lesson_number: number;
  title: string;
  type: 'video' | 'reading' | 'lecture' | 'project' | 'other';
  description?: string;
  content_text?: string;
  content_blocks?: ContentBlock[];
  duration?: string;
  language?: string;
  source_url?: string;
  is_accessible: boolean;
  access_note?: string;
  videos?: CourseVideo[];
  transcripts?: CourseTranscript[];
}

export interface CourseModule {
  module_number: number;
  title: string;
  description?: string;
  lessons: CourseLesson[];
}

export interface CourseReading {
  title: string;
  url: string;
  content_text: string;
  content_blocks?: ContentBlock[];
  language?: string;
}

export interface CourseContentCoverage {
  modules_count: number;
  lessons_count: number;
  accessible_lessons_count: number;
  readings_count: number;
  videos_count: number;
  playable_videos_count: number;
  transcripts_count: number;
  total_content_chars: number;
  total_transcript_chars: number;
  unavailable_items_count: number;
}

export interface CourseContentMetadata {
  extraction_strategy?: string;
  content_coverage?: CourseContentCoverage;
  content_extracted_at?: string;
  content_notes?: string[];
}

export interface Course {
  course_id: string;
  title: string;
  description: string;
  original_html?: string;
  original_content?: string;
  content_blocks?: ContentBlock[];
  processed_text?: string;
  search_content?: string;
  category: string;
  subcategory: string;
  topics: string[];
  skills: string[];
  learning_objectives?: string[];
  syllabus?: SyllabusModule[];
  modules?: CourseModule[];
  readings?: CourseReading[];
  videos?: CourseVideo[];
  transcripts?: CourseTranscript[];
  content_metadata?: CourseContentMetadata;
  prerequisites?: string;
  instructors?: string[];
  difficulty: string;
  provider: string;
  platform_logo?: string;
  duration: string;
  duration_weeks: number | null;
  price: string;
  price_amount: number | null;
  language?: string;
  detected_language?: string;
  detected_encoding?: string;
  course_url: string;
  source_url?: string;
  canonical_url?: string;
  is_synthetic: boolean;
  source_type?: 'crawled' | 'synthetic';
  added_at: string;
  crawled_at?: string | null;
  extraction_timestamp?: string | null;
  course_updated_at?: string | null;
  content_hash?: string;
  extraction_status?: 'complete' | 'partial' | 'incomplete';
  metadata_availability?: Record<string, boolean>;
  recommended: boolean;
  rating: number | null;
  review_count?: number | null;
  enrolled_students: number | null;
  similarity_score?: number;
  semantic_similarity?: number | null;
  lexical_similarity?: number;
  shared_skills?: string[];
  shared_topics?: string[];
}

export interface FacetOption {
  name: string;
  count: number;
}

export interface DurationOption {
  label: string;
  max_weeks: number;
}

export interface Facets {
  categories: FacetOption[];
  difficulties: FacetOption[];
  providers: FacetOption[];
  prices: FacetOption[];
  languages?: FacetOption[];
  sources?: FacetOption[];
  durations: DurationOption[];
}

export interface MatchedTermBreakdown {
  stem: string;
  term: string;
  tf: number;
  weighted_tf?: number;
  df: number;
  idf: number;
  contribution: number;
  fields: string[];
  is_expanded?: boolean;
}

export interface HybridDetail {
  bm25_score: number;
  bm25_rank: number | null;
  semantic_score: number;
  semantic_rank: number | null;
  fusion: 'rrf' | 'linear';
}

export interface PageRankInfo {
  enabled: boolean;
  applied: boolean;
  available: boolean;
  status: string;
  message: string;
  source: string;
  formula: string;
  job_id: string | null;
  seed_url: string | null;
  node_count: number;
  edge_count: number;
  dangling_nodes_count: number;
  converged: boolean;
  iterations: number;
  weight_sum: number;
  matched_results_count: number;
  combination_formula: string | null;
}

export interface SearchResultItem {
  course: Course;
  score: number;
  base_score?: number;
  pagerank_score?: number | null;
  rank: number;
  matched_terms: MatchedTermBreakdown[];
  hybrid_detail?: HybridDetail | null;
}

export interface PipelineTrace {
  raw: string;
  detected_language?: string;
  normalized: string;
  tokens: string[];
  removed_stopwords: string[];
  filtered_tokens: string[];
  lemmatized_tokens?: string[];
  lemma_mapping?: Array<{ token: string; lemma: string }>;
  stemmed_tokens: string[];
  stem_mapping: Array<{ token: string; stem: string }>;
}

export interface ExpandedTerm {
  term: string;
  stem: string;
  source: 'synonym' | 'pmi';
  weight: number;
}

export interface SpellingInfo {
  has_correction: boolean;
  corrected_query: string;
  corrections: Array<{ original: string; suggested: string }>;
  corrected_result_count?: number;
}

export interface ModelComparisonItem {
  course_id: string;
  title: string;
  category: string;
  provider?: string;
  score: number;
  rank: number;
}

export interface SearchResponse {
  query: string;
  model: RankingModel;
  has_boolean?: boolean;
  cross_language?: boolean;
  total_matches: number;
  page?: number;
  page_size?: number;
  total_pages?: number;
  response_time_ms?: number;
  results: SearchResultItem[];
  pipeline: PipelineTrace | null;
  expanded_terms?: ExpandedTerm[];
  spelling: SpellingInfo;
  related_keywords: string[];
  model_comparison: Record<'hybrid' | 'semantic' | 'bm25' | 'cosine' | 'vsm' | 'tfidf', ModelComparisonItem[]> | null;
  semantic_backend?: string | null;
  fusion_method?: 'rrf' | 'linear' | null;
  use_pagerank?: boolean;
  pagerank_info?: PageRankInfo | null;
  facets: Facets;
}

export interface OcrExtractResponse {
  extracted_text: string;
  confidence: number;
  languages: string;
}

export interface OcrSearchResponse {
  extracted_text: string;
  confidence: number;
  search_response: SearchResponse | null;
}

export interface HomePayload {
  dataset_meta: {
    dataset_name: string;
    is_synthetic: boolean;
    notice: string;
    total_courses: number;
    crawled_courses?: number;
    synthetic_courses?: number;
  };
  facets: Facets;
  recommended: Course[];
  recent: Course[];
  index_stats: {
    total_documents: number;
    vocabulary_size: number;
    total_postings: number;
    dense_embeddings?: number;
  };
}

export interface SuggestResponse {
  query: string;
  suggestions: Array<{ text: string; type: string; course_id?: string }>;
  spelling: SpellingInfo;
}

export interface EvaluatedDocumentItem {
  course_id: string;
  title: string;
  category: string;
  score: number;
  relevant: boolean;
  rank: number | null;
}

export interface QueryEvaluation {
  query_id: string;
  query: string;
  description: string;
  model: EvalModelKey;
  cutoff_k: number;
  total_relevant: number;
  total_retrieved: number;
  retrieved_at_k: number;
  tp_count: number;
  fp_count: number;
  fn_count: number;
  precision: number;
  recall: number;
  f1_score: number;
  precision_at_5: number;
  precision_at_10: number;
  average_precision: number;
  reciprocal_rank: number;
  ndcg_at_k: number;
  response_time_ms: number;
  semantic_backend?: string | null;
  pr_curve: Array<{ k: number; precision: number; recall: number }>;
  relevant_retrieved: EvaluatedDocumentItem[];
  irrelevant_retrieved: EvaluatedDocumentItem[];
  relevant_missed: EvaluatedDocumentItem[];
}

export interface ModelEvaluationSummary {
  model: EvalModelKey;
  semantic_backend?: string | null;
  mean_precision: number;
  mean_recall: number;
  mean_f1: number;
  mean_precision_at_5: number;
  mean_precision_at_10: number;
  map: number;
  mrr: number;
  mean_ndcg: number;
  mean_response_time_ms: number;
}

export interface EvaluationResponse {
  cutoff_k: number;
  num_queries: number;
  total_corpus_courses?: number;
  dense_embeddings_loaded?: number;
  model_comparison: ModelEvaluationSummary[];
  by_model: Record<
    EvalModelKey,
    {
      model: EvalModelKey;
      num_queries: number;
      cutoff_k: number;
      semantic_backend?: string | null;
      summary: Omit<ModelEvaluationSummary, 'model' | 'semantic_backend'>;
      queries: QueryEvaluation[];
    }
  >;
}

export interface SearchHistoryEntry {
  id: string;
  query: string;
  correctedQuery?: string;
  model: RankingModel;
  filters: Record<string, string>;
  totalMatches: number;
  topScore: number;
  searchType?: 'text' | 'ocr';
  timestamp: string;
}

export interface IndexStatsResponse {
  stats: {
    total_documents: number;
    vocabulary_size: number;
    surface_vocabulary_size: number;
    total_postings: number;
    avg_document_length: number;
    top_indexed_terms: Array<{
      stem: string;
      example_word: string;
      df: number;
      idf: number;
    }>;
  };
  trace?: PipelineTrace;
  term_inspection?: {
    raw_term: string;
    stem: string | null;
    df: number;
    idf: number;
    bm25_idf?: number;
    postings: Array<{
      doc_id: string;
      raw_tf: number;
      weighted_tf: number;
      fields: string[];
      positions?: Record<string, number[]>;
    }>;
  };
}

export interface PlatformRegistryItem {
  id: string;
  name: string;
  domain: string;
  url: string;
  enabled: boolean;
  method: string;
  robots_status: string;
  reason: string | null;
  logo: string;
  last_crawl_date: string | null;
  last_status: string;
  last_added: number;
  last_updated: number;
}

export interface CrawlLogEntry {
  id?: number;
  source_name: string;
  source_domain: string;
  status: string;
  urls_discovered: number;
  courses_extracted?: number;
  courses_added: number;
  courses_updated?: number;
  courses_skipped: number;
  failed_extractions?: number;
  errors: string[];
  started_at: string;
  finished_at: string;
}

export interface CrawlResponse {
  total_added: number;
  total_updated?: number;
  reports: CrawlLogEntry[];
  new_courses: Array<{
    course_id: string;
    title: string;
    provider: string;
    category: string;
    course_url: string;
  }>;
  dataset_meta: HomePayload['dataset_meta'];
}

export interface AnalyticsResponse {
  total_courses: number;
  courses_per_platform: FacetOption[];
  courses_per_category: FacetOption[];
  courses_per_language: FacetOption[];
  difficulty_distribution: FacetOption[];
  price_distribution: FacetOption[];
  extraction_completeness: FacetOption[];
  crawling_stats: {
    total_runs: number;
    total_extracted: number;
    total_failed: number;
    success_rate_pct: number;
    by_platform: Array<{
      source_name: string;
      source_domain: string;
      runs: number;
      urls_discovered: number;
      courses_extracted: number;
      courses_added: number;
      courses_updated: number;
      courses_skipped: number;
      failed_extractions: number;
      last_crawl_date: string;
      last_status: string;
    }>;
  };
  most_searched_topics: Array<{ query: string; count: number }>;
}

export type SearchTab = 'all' | 'courses' | 'images' | 'videos' | 'news' | 'books' | 'web';

export type ImageSizeFilter = 'all' | 'large' | 'medium' | 'small';
export type ImageTypeFilter = 'all' | 'photo' | 'illustration' | 'diagram';
export type ImageColorFilter = 'all' | 'transparent' | 'blue' | 'green' | 'red' | 'yellow' | 'monochrome';
export type ImageRightsFilter = 'all' | 'cc' | 'commercial' | 'public_domain';

export interface ImageSearchFilters {
  size: ImageSizeFilter;
  type: ImageTypeFilter;
  color: ImageColorFilter;
  source: string;
  rights: ImageRightsFilter;
  sort: 'relevance' | 'resolution';
}

export interface ImageResultItem {
  id: string;
  title: string;
  description: string;
  image_url: string;
  thumbnail_url: string;
  source_page_url: string;
  source_name: string;
  source_domain: string;
  width: number | null;
  height: number | null;
  mime: string;
  size_bucket: string;
  image_type: string;
  license: string;
  license_url: string;
  rights_bucket: string;
  creator: string;
  sha1: string;
  tags: string[];
  related_api_url: string;
  course_id?: string;
  relevance_score?: number;
}

export interface ImageSearchResponse {
  query: string;
  page: number;
  page_size: number;
  total_results: number;
  has_more: boolean;
  duplicates_removed: number;
  broken_removed: number;
  response_time_ms: number;
  cached?: boolean;
  filters_applied: ImageSearchFilters;
  available_sources: FacetOption[];
  suggestions: string[];
  results: ImageResultItem[];
}

export interface RelatedImagesResponse {
  related: ImageResultItem[];
  cached?: boolean;
}

export interface VerticalSearchItem {
  id: string;
  title: string;
  snippet: string;
  url: string;
  source_name: string;
  source_domain: string;
  thumbnail_url: string;
  creator: string;
  published_at: string;
  kind: string;
}

export interface VerticalSearchResponse {
  query: string;
  tab: string;
  page: number;
  total_results: number;
  response_time_ms: number;
  results: VerticalSearchItem[];
}

