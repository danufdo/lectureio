import type {
  CardDiagnostics,
  ChapterResult,
  Flashcard,
  JobResponse,
  JobStage,
  JobStatus,
  JobSummary,
  JobResult,
} from '../types';

export const ACTIVE_STATUSES: readonly JobStatus[] = ['queued', 'running'];

export function isActiveStatus(status: JobStatus | null | undefined): boolean {
  return status === 'queued' || status === 'running';
}

export interface StageDefinition {
  key: JobStage;
  label: string;
}

export const PIPELINE_STAGES: readonly StageDefinition[] = [
  { key: 'normalizing', label: 'Normalizing audio' },
  { key: 'transcribing', label: 'Transcribing' },
  { key: 'chaptering', label: 'Chaptering' },
  { key: 'summarizing', label: 'Summarizing' },
  { key: 'generating_flashcards', label: 'Generating flashcards' },
  { key: 'exporting', label: 'Exporting' },
];

export const FLASHCARDS_ONLY_STAGES: readonly StageDefinition[] = [
  { key: 'transcribing', label: 'Transcribing (skipped)' },
  { key: 'chaptering', label: 'Chaptering (skipped)' },
  { key: 'summarizing', label: 'Summarizing (skipped)' },
  { key: 'generating_flashcards', label: 'Generating flashcards' },
  { key: 'exporting', label: 'Exporting' },
];

export interface FlatCard extends Flashcard {
  chapterNumber: number;
  chapterStart: number;
  chapterSummary: string;
  flatIndex: number;
}

export function flattenCards(
  result: { chapters?: ChapterResult[] | null } | null | undefined,
): FlatCard[] {
  const chapters = Array.isArray(result?.chapters) ? result.chapters : [];
  const cards: FlatCard[] = [];
  chapters.forEach((chapter) => {
    const chapterCards = Array.isArray(chapter?.cards) ? chapter.cards : [];
    chapterCards.forEach((card) => {
      cards.push({
        ...card,
        chapterNumber: chapter.id,
        chapterStart: chapter.start,
        chapterSummary: chapter.summary,
        flatIndex: cards.length,
      });
    });
  });
  return cards;
}

export function countCards(result: JobResult | null | undefined): number {
  if (typeof result?.total_cards === 'number' && Number.isFinite(result.total_cards)) {
    return result.total_cards;
  }
  return flattenCards(result).length;
}

export interface AggregatedDiagnostics {
  candidates: number;
  kept: number;
  rejected: Record<string, number>;
  attempts: number;
  profiles: string[];
}

export function aggregateDiagnostics(
  chapters: ChapterResult[] | null | undefined,
): AggregatedDiagnostics | null {
  const diagnostics = (chapters ?? [])
    .map((chapter) => chapter?.card_diagnostics)
    .filter((value): value is CardDiagnostics => Boolean(value));
  if (!diagnostics.length) return null;

  const rejected: Record<string, number> = {};
  let candidates = 0;
  let kept = 0;
  let attempts = 0;
  const profiles = new Set<string>();

  for (const item of diagnostics) {
    candidates += Number.isFinite(item.candidates) ? item.candidates : 0;
    kept += Number.isFinite(item.kept) ? item.kept : 0;
    attempts += Number.isFinite(item.attempts) ? item.attempts : 0;
    if (item.filter_profile) profiles.add(item.filter_profile);
    for (const [reason, count] of Object.entries(item.rejected ?? {})) {
      if (Number.isFinite(count)) rejected[reason] = (rejected[reason] ?? 0) + count;
    }
  }
  return { candidates, kept, rejected, attempts, profiles: [...profiles] };
}

export function summarizeTimings(timings: Record<string, number> | null | undefined): number {
  return Object.values(timings ?? {}).reduce(
    (total, value) => total + (Number.isFinite(value) && value > 0 ? value : 0),
    0,
  );
}

export function toJobSummary(job: JobSummary): JobSummary {
  const { result: _result, ...summary } = job as JobSummary & { result?: unknown };
  return summary;
}

export function mergeJobIntoList(jobs: JobSummary[], job: JobSummary): JobSummary[] {
  const without = jobs.filter((item) => item.job_id !== job.job_id);
  return [toJobSummary(job), ...without]
    .sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
    .slice(0, 20);
}

export function getElapsedSeconds(job: JobSummary, now = Date.now()): number | null {
  const start = job.started_at ?? job.created_at;
  if (!start) return null;
  const startDate = new Date(start).getTime();
  if (Number.isNaN(startDate)) return null;
  const end = job.finished_at ? new Date(job.finished_at).getTime() : now;
  const endTime = Number.isNaN(end) ? now : end;
  return Math.max(0, (endTime - startDate) / 1000);
}

export function isAudioAvailable(job: JobResponse | null): boolean {
  if (!job) return false;
  if (job.result) return true;
  if (job.status === 'succeeded') return true;
  const pastNormalizing: JobStage[] = [
    'transcribing',
    'chaptering',
    'summarizing',
    'generating_flashcards',
    'exporting',
    'complete',
  ];
  return pastNormalizing.includes(job.stage);
}

export function describeRejectionReason(reason: string): string {
  return reason
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
