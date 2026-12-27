import {
  BookOpen,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileText,
  Info,
  Lock,
  Play,
  RefreshCw,
  Video,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { extractCourseEducationalContent } from '../api/client';
import type {
  ContentBlock,
  Course,
  CourseTranscript,
  CourseVideo,
} from '../types/ir';

interface CourseEducationalContentProps {
  course: Course;
  onCourseUpdated?: (updated: Course) => void;
}

const ALLOWED_EMBED_HOSTS = new Set([
  'www.youtube.com',
  'youtube.com',
  'www.youtube-nocookie.com',
  'youtube-nocookie.com',
  'player.vimeo.com',
]);

const ALLOWED_DIRECT_VIDEO_HOSTS = new Set([
  'see.stanford.edu',
  'ocw.mit.edu',
  'archive.org',
  'www.archive.org',
]);

function getSafeEmbedUrl(url?: string): string {
  if (!url) return '';
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== 'https:') return '';
    const host = parsed.hostname.toLowerCase();
    if (!ALLOWED_EMBED_HOSTS.has(host)) return '';
    if (host.includes('youtube') && !/^\/embed\/[A-Za-z0-9_-]{11}$/.test(parsed.pathname)) {
      return '';
    }
    if (host === 'player.vimeo.com' && !/^\/video\/\d{6,12}$/.test(parsed.pathname)) {
      return '';
    }
    return parsed.toString();
  } catch {
    return '';
  }
}

function getSafeDirectVideoUrl(url?: string): string {
  if (!url) return '';
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== 'https:') return '';
    if (!ALLOWED_DIRECT_VIDEO_HOSTS.has(parsed.hostname.toLowerCase())) return '';
    if (!/\.(mp4|webm|m3u8)$/i.test(parsed.pathname)) return '';
    return parsed.toString();
  } catch {
    return '';
  }
}

function isSafeHttpsUrl(url?: string): boolean {
  if (!url) return false;
  try {
    return new URL(url).protocol === 'https:';
  } catch {
    return false;
  }
}

function renderEducationalBlock(block: ContentBlock, idx: number) {
  if (block.type === 'heading' && block.text) {
    const level = Math.min(Math.max(block.level || 3, 2), 4);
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
    const ListTag = block.ordered ? 'ol' : 'ul';
    return (
      <ListTag
        key={idx}
        className={`${block.ordered ? 'list-decimal' : 'list-disc'} ps-5 space-y-1 text-sm text-slate-700`}
        dir="auto"
      >
        {block.items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ListTag>
    );
  }
  if (block.type === 'code' && block.text) {
    return (
      <pre
        key={idx}
        className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-900 p-3 text-xs font-mono text-slate-100"
      >
        <code>{block.text}</code>
      </pre>
    );
  }
  if (!block.text) return null;
  return (
    <p key={idx} className="text-sm text-slate-700 leading-relaxed whitespace-pre-line" dir="auto">
      {block.text}
    </p>
  );
}

export function CourseEducationalContent({
  course,
  onCourseUpdated,
}: CourseEducationalContentProps) {
  const modules = Array.isArray(course.modules) ? course.modules : [];
  const readings = Array.isArray(course.readings) ? course.readings : [];
  const videos = Array.isArray(course.videos) ? course.videos : [];
  const transcripts = Array.isArray(course.transcripts) ? course.transcripts : [];
  const meta = course.content_metadata || {};
  const coverage = meta.content_coverage;
  const notes = Array.isArray(meta.content_notes) ? meta.content_notes : [];

  const playableVideos = videos.filter(
    (v) => v.is_playable && (Boolean(getSafeEmbedUrl(v.embed_url)) || Boolean(getSafeDirectVideoUrl(v.direct_url)))
  );

  const [selectedVideoId, setSelectedVideoId] = useState<string>('');
  const [expandedModules, setExpandedModules] = useState<Record<number, boolean>>({ 0: true });
  const [expandedReadings, setExpandedReadings] = useState<Record<number, boolean>>({});
  const [expandedTranscripts, setExpandedTranscripts] = useState<Record<string, boolean>>({});
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedVideoId(playableVideos[0]?.id || '');
    setExpandedModules({ 0: true });
    setExpandedReadings({});
    setExpandedTranscripts({});
    setExtractError(null);
    // Reset viewer selection when navigating to a different course.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [course.course_id]);

  const activeVideo: CourseVideo | undefined =
    playableVideos.find((v) => v.id === selectedVideoId) || playableVideos[0];

  const activeEmbedUrl = activeVideo ? getSafeEmbedUrl(activeVideo.embed_url) : '';
  const activeDirectUrl = activeVideo ? getSafeDirectVideoUrl(activeVideo.direct_url) : '';
  const activeTranscript: CourseTranscript | undefined = activeVideo
    ? transcripts.find(
        (t) => t.video_id === activeVideo.id || t.lesson_title === activeVideo.lesson_title
      )
    : undefined;

  const hasExtracted = Boolean(meta.extraction_strategy);
  const totalContentItems = modules.length + readings.length + playableVideos.length + transcripts.length;

  async function handleRefreshExtraction() {
    setExtracting(true);
    setExtractError(null);
    try {
      const res = await extractCourseEducationalContent(course.course_id);
      if (res.course && onCourseUpdated) {
        onCourseUpdated(res.course);
      }
    } catch (err) {
      setExtractError(err instanceof Error ? err.message : 'Failed to extract course content.');
    } finally {
      setExtracting(false);
    }
  }

  return (
    <section
      id="extracted-educational-content"
      className="border-t border-slate-200 pt-8 space-y-8"
      aria-label="Extracted Educational Content"
    >
      {/* Header & Honest Coverage Summary */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <h2 className="text-lg font-bold text-slate-900">
            Extracted Educational Content &amp; Lectures
          </h2>
          <p className="text-xs text-slate-600 leading-relaxed max-w-3xl">
            Original lesson structure, educational readings, official embedded videos, and verbatim
            transcripts retrieved directly from {course.provider}. Content is preserved in its original
            language without summarization or fabrication.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRefreshExtraction}
          disabled={extracting}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-blue-600 hover:text-blue-700 disabled:opacity-60 transition-colors shrink-0 cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${extracting ? 'animate-spin' : ''}`} aria-hidden="true" />
          <span>{extracting ? 'Extracting…' : hasExtracted ? 'Refresh Content' : 'Extract Content'}</span>
        </button>
      </div>

      {extractError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          {extractError}
        </div>
      )}

      {/* Coverage Metrics Row */}
      {hasExtracted && coverage && (
        <dl className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4 sm:grid-cols-5">
          <div>
            <dt className="text-xs text-slate-500">Modules</dt>
            <dd className="mt-0.5 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {coverage.modules_count}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Lessons Listed</dt>
            <dd className="mt-0.5 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {coverage.lessons_count}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Readings</dt>
            <dd className="mt-0.5 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {coverage.readings_count}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Playable Videos</dt>
            <dd className="mt-0.5 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {playableVideos.length}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Verbatim Transcripts</dt>
            <dd className="mt-0.5 font-mono text-sm font-semibold text-slate-900 tabular-nums">
              {transcripts.length}
            </dd>
          </div>
        </dl>
      )}

      {/* Honest Access / Extraction Notes */}
      {notes.length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700 space-y-1">
          {notes.map((note, idx) => (
            <p key={idx} className="flex items-start gap-2">
              <Info className="h-3.5 w-3.5 text-blue-700 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{note}</span>
            </p>
          ))}
        </div>
      )}

      {!hasExtracted && totalContentItems === 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/50 p-6 text-center text-sm text-slate-600">
          Deep educational content has not been extracted for this course yet. Use{' '}
          <strong className="text-slate-800">Extract Content</strong> to inspect the source course page
          for accessible modules, readings, videos, and transcripts.
        </div>
      )}

      {/* Playable Course Videos & Linked Verbatim Transcript */}
      {playableVideos.length > 0 && activeVideo && (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <Video className="h-4 w-4 text-blue-700" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-slate-900">
              Course Videos ({playableVideos.length} publicly playable)
            </h3>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            {/* Video Player Column */}
            <div className="lg:col-span-2 space-y-3">
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-950 aspect-video">
                {activeEmbedUrl ? (
                  <iframe
                    key={activeEmbedUrl}
                    src={activeEmbedUrl}
                    title={activeVideo.title}
                    className="h-full w-full"
                    sandbox="allow-scripts allow-same-origin allow-presentation"
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    referrerPolicy="strict-origin-when-cross-origin"
                    allowFullScreen
                  />
                ) : activeDirectUrl ? (
                  <video
                    key={activeDirectUrl}
                    src={activeDirectUrl}
                    controls
                    preload="metadata"
                    className="h-full w-full"
                  >
                    Your browser does not support embedded video playback.
                  </video>
                ) : null}
              </div>

              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-0.5">
                  <p className="text-sm font-semibold text-slate-900" dir="auto">
                    {activeVideo.title}
                  </p>
                  <p className="text-xs text-slate-500">
                    {activeVideo.module_title}
                    {activeVideo.duration ? ` · ${activeVideo.duration}` : ''}
                    {activeVideo.has_transcript ? ' · Transcript available' : ' · No public transcript'}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3 text-xs">
                  {activeDirectUrl && activeEmbedUrl && (
                    <a
                      href={activeDirectUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-blue-700 hover:underline"
                    >
                      <span>Direct MP4</span>
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  )}
                  {isSafeHttpsUrl(activeVideo.source_page_url) && (
                    <a
                      href={activeVideo.source_page_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-blue-700 hover:underline"
                    >
                      <span>Source Lecture</span>
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  )}
                </div>
              </div>

              {/* Linked Full Verbatim Transcript */}
              {activeTranscript && (
                <div className="rounded-xl border border-slate-200 bg-slate-50/70">
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedTranscripts((prev) => ({
                        ...prev,
                        [activeTranscript.video_id]: !prev[activeTranscript.video_id],
                      }))
                    }
                    className="flex w-full items-center justify-between gap-2 px-4 py-3 text-xs font-semibold text-slate-800 hover:text-blue-700 cursor-pointer"
                  >
                    <span className="inline-flex items-center gap-2">
                      <FileText className="h-3.5 w-3.5 text-blue-700" aria-hidden="true" />
                      <span>
                        Full Verbatim Transcript ({activeTranscript.language},{' '}
                        {activeTranscript.format.toUpperCase()},{' '}
                        {activeTranscript.text.length.toLocaleString()} chars)
                      </span>
                    </span>
                    {expandedTranscripts[activeTranscript.video_id] ? (
                      <ChevronUp className="h-4 w-4 shrink-0" />
                    ) : (
                      <ChevronDown className="h-4 w-4 shrink-0" />
                    )}
                  </button>
                  {expandedTranscripts[activeTranscript.video_id] && (
                    <div className="border-t border-slate-200 px-4 py-4 space-y-3">
                      {isSafeHttpsUrl(activeTranscript.source_url) && (
                        <a
                          href={activeTranscript.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                        >
                          <span>Original Transcript File</span>
                          <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      )}
                      <div
                        dir="auto"
                        className="max-h-96 overflow-y-auto rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-800 leading-relaxed whitespace-pre-line"
                      >
                        {activeTranscript.text}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Lecture Video Selector List */}
            <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
              <div className="border-b border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs font-semibold text-slate-700">
                Lecture Playlist ({playableVideos.length})
              </div>
              <ul className="divide-y divide-slate-100 max-h-96 overflow-y-auto">
                {playableVideos.map((vid, idx) => {
                  const isActive = vid.id === activeVideo.id;
                  return (
                    <li key={vid.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedVideoId(vid.id)}
                        className={`flex w-full items-start gap-2.5 px-3.5 py-3 text-start transition-colors cursor-pointer ${
                          isActive ? 'bg-blue-50 text-blue-900' : 'hover:bg-slate-50 text-slate-700'
                        }`}
                      >
                        <Play
                          className={`h-3.5 w-3.5 mt-0.5 shrink-0 ${
                            isActive ? 'text-blue-700 fill-blue-700' : 'text-slate-400'
                          }`}
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1 space-y-0.5">
                          <p className="text-xs font-medium leading-snug line-clamp-2" dir="auto">
                            {idx + 1}. {vid.title}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {vid.provider === 'youtube' ? 'YouTube Embed' : vid.provider === 'vimeo' ? 'Vimeo Embed' : 'Direct Video'}
                            {vid.duration ? ` · ${vid.duration}` : ''}
                            {vid.has_transcript ? ' · Transcript' : ''}
                          </p>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Course Modules & Lessons */}
      {modules.length > 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">
            Course Modules &amp; Lessons ({modules.length}{' '}
            {modules.length === 1 ? 'module' : 'modules'})
          </h3>

          <div className="space-y-2.5">
            {modules.map((mod, mIdx) => {
              const isOpen = Boolean(expandedModules[mIdx]);
              return (
                <div
                  key={`${mod.module_number}-${mIdx}`}
                  className="rounded-xl border border-slate-200 bg-white overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedModules((prev) => ({ ...prev, [mIdx]: !prev[mIdx] }))
                    }
                    className="flex w-full items-center justify-between gap-3 px-4 py-3.5 text-start hover:bg-slate-50 transition-colors cursor-pointer"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="text-sm font-semibold text-slate-900" dir="auto">
                        {mod.module_number}. {mod.title}
                      </p>
                      <p className="text-xs text-slate-500">
                        {mod.lessons.length} {mod.lessons.length === 1 ? 'item' : 'items'}
                      </p>
                    </div>
                    {isOpen ? (
                      <ChevronUp className="h-4 w-4 text-slate-500 shrink-0" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-slate-500 shrink-0" />
                    )}
                  </button>

                  {isOpen && (
                    <div className="border-t border-slate-200 bg-slate-50/40 px-4 py-3.5 space-y-3">
                      {mod.description && (
                        <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line" dir="auto">
                          {mod.description}
                        </p>
                      )}
                      {mod.lessons.length > 0 && (
                        <ol className="divide-y divide-slate-200/80 rounded-lg border border-slate-200 bg-white">
                          {mod.lessons.map((lesson, lIdx) => {
                            const linkedVideo = lesson.videos?.[0];
                            const hasPlayable =
                              linkedVideo &&
                              (Boolean(getSafeEmbedUrl(linkedVideo.embed_url)) ||
                                Boolean(getSafeDirectVideoUrl(linkedVideo.direct_url)));
                            return (
                              <li key={`${lesson.lesson_number}-${lIdx}`} className="p-3.5 space-y-1.5">
                                <div className="flex flex-wrap items-start justify-between gap-2">
                                  <div className="flex items-start gap-2 min-w-0">
                                    {hasPlayable ? (
                                      <Video className="h-3.5 w-3.5 text-blue-700 mt-0.5 shrink-0" aria-hidden="true" />
                                    ) : lesson.is_accessible ? (
                                      <BookOpen className="h-3.5 w-3.5 text-emerald-700 mt-0.5 shrink-0" aria-hidden="true" />
                                    ) : (
                                      <Lock className="h-3.5 w-3.5 text-slate-400 mt-0.5 shrink-0" aria-hidden="true" />
                                    )}
                                    <div className="space-y-0.5 min-w-0">
                                      <p className="text-sm font-medium text-slate-900" dir="auto">
                                        {lesson.lesson_number}. {lesson.title}
                                      </p>
                                      <p className="text-[11px] text-slate-500 uppercase tracking-wide">
                                        {lesson.type}
                                        {lesson.duration ? ` · ${lesson.duration}` : ''}
                                        {lesson.language ? ` · ${lesson.language}` : ''}
                                      </p>
                                    </div>
                                  </div>

                                  {hasPlayable && linkedVideo && (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setSelectedVideoId(linkedVideo.id);
                                        document
                                          .getElementById('extracted-educational-content')
                                          ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                                      }}
                                      className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100 cursor-pointer shrink-0"
                                    >
                                      <Play className="h-3 w-3" aria-hidden="true" />
                                      <span>Play</span>
                                    </button>
                                  )}
                                </div>

                                {lesson.description && (
                                  <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line ps-5" dir="auto">
                                    {lesson.description}
                                  </p>
                                )}
                                {!lesson.is_accessible && lesson.access_note && (
                                  <p className="text-[11px] text-slate-500 italic ps-5">
                                    {lesson.access_note}
                                  </p>
                                )}
                              </li>
                            );
                          })}
                        </ol>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Educational Readings & Lecture Notes (Verbatim) */}
      {readings.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-blue-700" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-slate-900">
              Educational Readings &amp; Materials ({readings.length})
            </h3>
          </div>

          <div className="space-y-2.5">
            {readings.map((rd, rIdx) => {
              const isOpen = Boolean(expandedReadings[rIdx]);
              return (
                <div
                  key={`${rd.title}-${rIdx}`}
                  className="rounded-xl border border-slate-200 bg-white overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedReadings((prev) => ({ ...prev, [rIdx]: !prev[rIdx] }))
                    }
                    className="flex w-full items-center justify-between gap-3 px-4 py-3 text-start hover:bg-slate-50 transition-colors cursor-pointer"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="text-sm font-semibold text-slate-900" dir="auto">
                        {rd.title}
                      </p>
                      <p className="text-xs text-slate-500">
                        {rd.language || 'Unknown'} · {rd.content_text.length.toLocaleString()} chars verbatim
                      </p>
                    </div>
                    {isOpen ? (
                      <ChevronUp className="h-4 w-4 text-slate-500 shrink-0" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-slate-500 shrink-0" />
                    )}
                  </button>

                  {isOpen && (
                    <div className="border-t border-slate-200 bg-slate-50/40 px-4 py-4 space-y-3">
                      {isSafeHttpsUrl(rd.url) && (
                        <a
                          href={rd.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                        >
                          <span>Original Reading Page</span>
                          <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      )}
                      <div className="max-h-96 overflow-y-auto rounded-lg border border-slate-200 bg-white p-4 space-y-3">
                        {Array.isArray(rd.content_blocks) && rd.content_blocks.length > 0 ? (
                          rd.content_blocks.map((blk, bIdx) => renderEducationalBlock(blk, bIdx))
                        ) : (
                          <p
                            dir="auto"
                            className="text-sm text-slate-800 leading-relaxed whitespace-pre-line"
                          >
                            {rd.content_text}
                          </p>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
