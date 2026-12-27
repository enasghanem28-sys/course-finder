import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Info,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchCourseDetails } from '../api/client';
import { CourseEducationalContent } from '../components/CourseEducationalContent';
import type { ContentBlock, Course } from '../types/ir';

interface CourseDetailPageProps {
  courseId: string;
  onBack: () => void;
  onViewCourse: (courseId: string) => void;
  onSearchCategory: (category: string) => void;
}

function isSafeHttpsUrl(url?: string): boolean {
  if (!url) return false;
  try {
    return new URL(url).protocol === 'https:';
  } catch {
    return false;
  }
}

function renderContentBlock(block: ContentBlock, idx: number) {
  if (block.type === 'heading') {
    const level = Math.min(Math.max(block.level || 2, 2), 4);
    const cls =
      level === 2
        ? 'text-base font-bold text-slate-900 pt-2'
        : level === 3
        ? 'text-sm font-semibold text-slate-900 pt-1'
        : 'text-xs font-semibold uppercase tracking-wide text-slate-700 pt-1';
    return (
      <h4 key={idx} className={cls} dir="auto">
        {block.text}
      </h4>
    );
  }
  if (block.type === 'list' && Array.isArray(block.items) && block.items.length > 0) {
    return (
      <ul key={idx} className="list-disc ps-5 space-y-1 text-sm text-slate-700" dir="auto">
        {block.items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    );
  }
  if (block.type === 'code') {
    return (
      <pre
        key={idx}
        className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-900 p-3 text-xs font-mono text-slate-100"
      >
        <code>{block.text}</code>
      </pre>
    );
  }
  if (block.type === 'table' && Array.isArray(block.rows) && block.rows.length > 0) {
    return (
      <div key={idx} className="overflow-x-auto rounded-lg border border-slate-200">
        <table className="w-full text-left text-xs border-collapse" dir="auto">
          <tbody className="divide-y divide-slate-100">
            {block.rows.map((row, rIdx) => (
              <tr key={rIdx} className={rIdx === 0 ? 'bg-slate-50 font-semibold text-slate-800' : ''}>
                {row.map((cell, cIdx) => (
                  <td key={cIdx} className="px-3 py-2 text-slate-700">
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  if (!block.text) return null;
  return (
    <p key={idx} className="text-sm text-slate-700 leading-relaxed whitespace-pre-line" dir="auto">
      {block.text}
    </p>
  );
}

export function CourseDetailPage({
  courseId,
  onBack,
  onViewCourse,
  onSearchCategory,
}: CourseDetailPageProps) {
  const [course, setCourse] = useState<Course | null>(null);
  const [similar, setSimilar] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [logoFailed, setLogoFailed] = useState(false);
  const [showContentBlocks, setShowContentBlocks] = useState(false);
  const [showProcessedText, setShowProcessedText] = useState(false);

  useEffect(() => {
    let mounted = true;
    // Clear stale course state immediately when courseId changes
    setCourse(null);
    setSimilar([]);
    setLoading(true);
    setError(null);
    setLogoFailed(false);
    setShowContentBlocks(false);
    setShowProcessedText(false);

    fetchCourseDetails(courseId)
      .then((res) => {
        if (!mounted) return;
        if (!res.course || res.course.course_id !== courseId) {
          setError(`Requested course (${courseId}) did not match the returned record.`);
          setLoading(false);
          return;
        }
        setCourse(res.course);
        setSimilar(res.similar_courses || []);
        setLoading(false);
      })
      .catch((err) => {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'Failed to load course');
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, [courseId]);

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8 space-y-6">
        <div className="h-8 w-36 rounded bg-slate-200 animate-pulse" />
        <div className="h-64 rounded-xl border border-slate-200 bg-white animate-pulse" />
      </div>
    );
  }

  if (error || !course) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8 space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 cursor-pointer"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to search</span>
        </button>
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error || 'Course not found.'}
        </div>
      </div>
    );
  }

  const primaryUrl = course.canonical_url || course.source_url || course.course_url;
  const hasSafeExternalUrl = isSafeHttpsUrl(primaryUrl);
  const fullOriginalDescription = course.original_content || course.description;
  const providerInitial = (course.provider || 'C').trim().charAt(0).toUpperCase();

  const priceDisplay = course.price
    ? course.price === 'Paid' && typeof course.price_amount === 'number'
      ? `Paid ($${course.price_amount})`
      : course.price
    : 'Not Available';

  const durationDisplay = course.duration
    ? `${course.duration}${course.duration_weeks && course.duration_weeks > 0 ? ` (${course.duration_weeks} wks)` : ''}`
    : 'Not Available';

  const ratingDisplay =
    typeof course.rating === 'number' && Number.isFinite(course.rating)
      ? `${course.rating.toFixed(1)} / 5.0${
          typeof course.review_count === 'number' ? ` (${course.review_count.toLocaleString()} reviews)` : ''
        }`
      : 'Not Available';

  const enrolledDisplay =
    typeof course.enrolled_students === 'number' && Number.isFinite(course.enrolled_students)
      ? course.enrolled_students.toLocaleString()
      : 'Not Available';

  const contentBlocks = Array.isArray(course.content_blocks) ? course.content_blocks : [];
  const learningObjectives = Array.isArray(course.learning_objectives) ? course.learning_objectives : [];
  const syllabus = Array.isArray(course.syllabus) ? course.syllabus : [];

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8 space-y-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-blue-700 transition-colors cursor-pointer"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>Back to results</span>
        </button>

        {hasSafeExternalUrl && (
          <a
            href={primaryUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap shrink-0"
          >
            <span>Visit {course.provider || 'Original Platform'}</span>
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        )}
      </div>

      {/* Main Course Card */}
      <article className="rounded-2xl border border-slate-200 bg-white p-6 sm:p-8 space-y-8">
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-slate-500">
            {course.platform_logo && isSafeHttpsUrl(course.platform_logo) && !logoFailed ? (
              <img
                src={course.platform_logo}
                alt=""
                onError={() => setLogoFailed(true)}
                className="h-5 w-5 rounded-full border border-slate-200 bg-white object-contain p-0.5"
              />
            ) : (
              <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-[10px] font-semibold text-slate-700">
                {providerInitial}
              </span>
            )}
            <span className="font-semibold text-slate-800">{course.provider}</span>
            <span aria-hidden="true">·</span>
            <span className="font-mono text-slate-600">{course.course_id}</span>
            <span aria-hidden="true">·</span>
            <button
              type="button"
              onClick={() => onSearchCategory(course.category)}
              className="font-medium text-blue-700 hover:underline cursor-pointer"
            >
              {course.category}
            </button>
            {course.subcategory && (
              <>
                <span aria-hidden="true">·</span>
                <span>{course.subcategory}</span>
              </>
            )}
            <span aria-hidden="true">·</span>
            <span>{course.language || 'Language Not Available'}</span>
            <span aria-hidden="true">·</span>
            <span
              className={`inline-flex items-center gap-1 font-medium ${
                course.extraction_status === 'complete' ? 'text-emerald-700' : 'text-amber-700'
              }`}
            >
              <BadgeCheck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                Source Extraction: {course.extraction_status === 'complete' ? 'Complete' : course.extraction_status === 'incomplete' ? 'Incomplete' : 'Partial'}
              </span>
            </span>
          </div>

          <h1
            dir="auto"
            className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900"
            style={{ textWrap: 'balance' }}
          >
            {course.title}
          </h1>

          <div className="space-y-1.5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Complete Original Course Description
            </h2>
            <p
              dir="auto"
              className="text-base text-slate-700 leading-relaxed max-w-4xl whitespace-pre-line"
            >
              {fullOriginalDescription || 'Not Available'}
            </p>
          </div>

          {course.extraction_status && course.extraction_status !== 'complete' && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
              <strong>
                {course.extraction_status === 'incomplete' ? 'Incomplete Source Extraction:' : 'Partial Source Extraction:'}
              </strong>{' '}
              Only fields explicitly present on the original source page are displayed. Sections not published by the source platform (such as syllabus, ratings, or prerequisites) remain marked{' '}
              <strong>Not Available</strong> without inference or estimation.
            </div>
          )}
        </div>

        {/* Complete Verified Metadata Grid (Unavailable fields explicitly shown as Not Available) */}
        <dl className="grid grid-cols-2 gap-5 border-y border-slate-200 py-5 sm:grid-cols-4">
          <div>
            <dt className="text-xs text-slate-500">Platform</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">{course.provider || 'Not Available'}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Level / Difficulty</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">{course.difficulty || 'Not Available'}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Duration</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900 tabular-nums">
              {durationDisplay}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Price</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900 tabular-nums">
              {priceDisplay}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Language</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {course.language || 'Not Available'}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Rating</dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {ratingDisplay}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Enrolled Learners</dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {enrolledDisplay}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Extracted Date</dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {course.extraction_timestamp
                ? new Date(course.extraction_timestamp).toLocaleDateString()
                : course.added_at || 'Not Available'}
            </dd>
          </div>
        </dl>

        {/* Learning Objectives & Syllabus (when extracted from official platform) */}
        {(learningObjectives.length > 0 || syllabus.length > 0) && (
          <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
            {learningObjectives.length > 0 && (
              <div className="space-y-3">
                <h2 className="text-sm font-semibold text-slate-900">
                  Learning Objectives ({learningObjectives.length})
                </h2>
                <ul className="list-disc ps-5 space-y-1.5 text-sm text-slate-700" dir="auto">
                  {learningObjectives.map((obj, idx) => (
                    <li key={idx}>{obj}</li>
                  ))}
                </ul>
              </div>
            )}

            {syllabus.length > 0 && (
              <div className="space-y-3">
                <h2 className="text-sm font-semibold text-slate-900">
                  Course Syllabus ({syllabus.length} {syllabus.length === 1 ? 'module' : 'modules'})
                </h2>
                <ol className="space-y-2.5 text-sm text-slate-700" dir="auto">
                  {syllabus.map((mod, idx) => (
                    <li key={idx} className="rounded-lg border border-slate-100 bg-slate-50/70 p-3 space-y-1">
                      <div className="font-semibold text-slate-900">
                        {idx + 1}. {mod.title}
                      </div>
                      {mod.description && (
                        <p className="text-xs text-slate-600 leading-relaxed whitespace-pre-line">
                          {mod.description}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </div>
        )}

        {/* Prerequisites & Instructors */}
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-1.5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-600">Prerequisites</h2>
            <p className="text-sm text-slate-800 leading-relaxed" dir="auto">
              {course.prerequisites && course.prerequisites.trim()
                ? course.prerequisites
                : 'Not Available'}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-1.5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-600">Instructors</h2>
            <p className="text-sm text-slate-800 leading-relaxed" dir="auto">
              {course.instructors && course.instructors.length > 0
                ? course.instructors.join(', ')
                : 'Not Available'}
            </p>
          </div>
        </div>

        {/* Complete Topics & Skills */}
        <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
          <div className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Covered Topics ({course.topics.length})
            </h2>
            {course.topics.length === 0 ? (
              <p className="text-sm text-slate-500">Not Available</p>
            ) : (
              <ul className="space-y-2 text-sm text-slate-700" dir="auto">
                {course.topics.map((topic) => (
                  <li key={topic} className="flex items-center justify-between border-b border-slate-100 pb-2">
                    <span>{topic}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Technical Skills ({course.skills.length})
            </h2>
            {course.skills.length === 0 ? (
              <p className="text-sm text-slate-500">Not Available</p>
            ) : (
              <ul className="space-y-2 text-sm text-slate-700" dir="auto">
                {course.skills.map((skill) => (
                  <li key={skill} className="flex items-center justify-between border-b border-slate-100 pb-2">
                    <span>{skill}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* Preserved Structural Content Blocks (Headings, Paragraphs, Lists, Tables, Code) */}
        {contentBlocks.length > 0 && (
          <div className="border-t border-slate-100 pt-4 space-y-3">
            <button
              type="button"
              onClick={() => setShowContentBlocks((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700 hover:text-blue-700 cursor-pointer"
            >
              <span>Full Extracted Source Page Blocks ({contentBlocks.length} structured sections)</span>
              {showContentBlocks ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {showContentBlocks && (
              <div className="rounded-xl border border-slate-200 bg-slate-50/50 p-5 space-y-3">
                {contentBlocks.map((blk, i) => renderContentBlock(blk, i))}
              </div>
            )}
          </div>
        )}

        {/* Extracted Educational Content, Playable Videos & Verbatim Transcripts */}
        <CourseEducationalContent
          course={course}
          onCourseUpdated={(updated) => setCourse(updated)}
        />

        {/* Course Source, Canonical URL & Provenance */}
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5 text-xs text-slate-600">
            <Info className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-semibold text-slate-800">
                Verified Course from {course.provider}
              </p>
              <p>
                Source URL:{' '}
                <span className="font-mono text-slate-700 break-all">{course.source_url || course.course_url}</span>
              </p>
              {course.canonical_url && course.canonical_url !== (course.source_url || course.course_url) && (
                <p>
                  Canonical URL:{' '}
                  <span className="font-mono text-slate-700 break-all">{course.canonical_url}</span>
                </p>
              )}
              <p className="text-slate-500">
                Extraction: <span className="font-mono">{course.extraction_status || 'complete'}</span>
                {course.detected_language && (
                  <> · Script: <span className="font-mono">{course.detected_language}</span></>
                )}
                {course.detected_encoding && (
                  <> · Encoding: <span className="font-mono">{course.detected_encoding}</span></>
                )}
                {course.extraction_timestamp && (
                  <> · Timestamp: <span className="font-mono">{new Date(course.extraction_timestamp).toLocaleString()}</span></>
                )}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => onSearchCategory(course.category)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:border-blue-600 hover:text-blue-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <span>Explore {course.category}</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>

            {hasSafeExternalUrl && (
              <a
                href={primaryUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap shrink-0"
              >
                <span>Visit {course.provider || 'Original Platform'}</span>
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </a>
            )}
          </div>
        </div>

        {/* Expandable Separate IR Processed Text */}
        {(course.search_content || course.processed_text) && (
          <div className="border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setShowProcessedText((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-blue-700 cursor-pointer"
            >
              <span>Inspect Separate IR Search Index Text (Original Content Remains Untouched)</span>
              {showProcessedText ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {showProcessedText && (
              <p dir="auto" className="mt-2.5 rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-mono text-xs text-slate-700 leading-relaxed break-words">
                {course.search_content || course.processed_text}
              </p>
            )}
          </div>
        )}
      </article>

      {/* Related Courses via Semantic + Lexical + Skill Similarity */}
      {similar.length > 0 && (
        <section className="space-y-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Recommended Related Courses
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Ranked using Sentence Transformer semantic similarity, L2-normalized TF-IDF cosine similarity, and shared category/skill overlap.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {similar.map((sim) => (
              <article
                key={sim.course_id}
                className="rounded-xl border border-slate-200 bg-white p-5 flex flex-col justify-between gap-4 hover:border-slate-300 transition-colors"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                    <span className="font-medium text-blue-700">{sim.category}</span>
                    {typeof sim.similarity_score === 'number' && (
                      <span className="font-mono text-slate-700 tabular-nums">
                        match = {sim.similarity_score.toFixed(4)}
                        {typeof sim.semantic_similarity === 'number' && ` · sem ${sim.semantic_similarity.toFixed(3)}`}
                      </span>
                    )}
                  </div>
                  <h3 className="text-base font-semibold text-slate-900" dir="auto">
                    <button
                      type="button"
                      onClick={() => onViewCourse(sim.course_id)}
                      className="text-start hover:text-blue-700 transition-colors cursor-pointer"
                    >
                      {sim.title}
                    </button>
                  </h3>
                  <p className="text-xs text-slate-600 leading-relaxed line-clamp-3" dir="auto">
                    {sim.original_content || sim.description}
                  </p>
                  {sim.shared_skills && sim.shared_skills.length > 0 && (
                    <p className="text-xs text-slate-500 pt-1">
                      <span className="font-medium text-slate-700">Shared skills:</span>{' '}
                      {sim.shared_skills.join(' · ')}
                    </p>
                  )}
                  {sim.shared_topics && sim.shared_topics.length > 0 && (
                    <p className="text-xs text-slate-500">
                      <span className="font-medium text-slate-700">Shared topics:</span>{' '}
                      {sim.shared_topics.join(' · ')}
                    </p>
                  )}
                </div>

                <div className="flex items-center justify-between gap-2 text-xs text-slate-500 pt-2 border-t border-slate-100">
                  <span>
                    {sim.provider} · {sim.difficulty || 'Level N/A'} · {sim.duration || 'Duration N/A'} ·{' '}
                    {sim.price ? (sim.price === 'Paid' && sim.price_amount ? `$${sim.price_amount}` : sim.price) : 'Price N/A'}
                  </span>
                  <button
                    type="button"
                    onClick={() => onViewCourse(sim.course_id)}
                    className="inline-flex items-center gap-1 font-medium text-blue-700 hover:text-blue-800 shrink-0 cursor-pointer"
                  >
                    <span>View Course</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
