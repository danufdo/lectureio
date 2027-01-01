import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CircleSlash,
  Clock,
  FileAudio,
  RotateCcw,
  Sparkles,
  UploadCloud,
  XCircle,
} from 'lucide-react';
import { formatBytes, formatDuration, formatProgress } from '../lib/format';
import {
  FLASHCARDS_ONLY_STAGES,
  PIPELINE_STAGES,
  getElapsedSeconds,
  isActiveStatus,
} from '../lib/jobHelpers';
import type { JobResponse } from '../types';
import { Badge, Button, Card, Spinner, StatusPill } from './ui';

interface JobProgressProps {
  job: JobResponse;
  onCancel: () => void;
  cancelPending: boolean;
  onRetry: () => void;
  canRetry: boolean;
  onNewUpload: () => void;
}

export function JobProgress({
  job,
  onCancel,
  cancelPending,
  onRetry,
  canRetry,
  onNewUpload,
}: JobProgressProps) {
  const active = isActiveStatus(job.status);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);

  const percent = formatProgress(job.progress);
  const elapsed = getElapsedSeconds(job, now);
  const stages = job.kind === 'flashcards_only' ? FLASHCARDS_ONLY_STAGES : PIPELINE_STAGES;
  const currentIndex = stages.findIndex((stage) => stage.key === job.stage);
  const succeeded = job.status === 'succeeded';

  const failureCopy: Record<'failed' | 'cancelled' | 'interrupted', { title: string; fallback: string }> = {
    failed: {
      title: 'Processing failed',
      fallback: 'Something went wrong while processing this recording.',
    },
    cancelled: {
      title: 'Job cancelled',
      fallback: 'This job was cancelled before it finished.',
    },
    interrupted: {
      title: 'Job interrupted',
      fallback: 'This job was interrupted by a server restart before it could finish.',
    },
  };
  const failure = job.status in failureCopy ? failureCopy[job.status as keyof typeof failureCopy] : null;

  return (
    <div className="space-y-5">
      <Card className="p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <FileAudio className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h2 className="truncate text-lg font-semibold tracking-tight text-slate-900">
                {job.source?.filename || 'Untitled session'}
              </h2>
              <p className="text-xs text-slate-500">
                {job.kind === 'flashcards_only' ? 'Flashcard regeneration' : 'Study pack generation'}
                {typeof job.source?.size_bytes === 'number'
                  ? ` · ${formatBytes(job.source.size_bytes)}`
                  : ''}
                {typeof job.source?.duration_sec === 'number'
                  ? ` · ${formatDuration(job.source.duration_sec)}`
                  : ''}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <StatusPill status={job.status} />
            {job.kind === 'flashcards_only' && <Badge tone="indigo">Reusing saved chapters</Badge>}
          </div>
        </div>

        {active && (
          <div className="mt-6">
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium text-slate-800" aria-live="polite">
                {job.message || (job.status === 'queued' ? 'Waiting in queue' : 'Working…')}
              </span>
              <span className="font-semibold tabular-nums text-indigo-700">{percent}%</span>
            </div>
            <div
              className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
              role="progressbar"
              aria-label="Job progress"
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className="h-full rounded-full bg-indigo-600 transition-[width] duration-500 motion-safe:transition-[width]"
                style={{ width: `${percent}%` }}
              />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                Elapsed {elapsed === null ? '—' : formatDuration(elapsed)}
              </span>
              {job.status === 'queued' &&
                typeof job.queue_position === 'number' &&
                job.queue_position > 0 && (
                  <span>Position {job.queue_position} in queue</span>
                )}
              <span className="capitalize">Stage: {job.stage.replace(/_/g, ' ')}</span>
            </div>
          </div>
        )}

        {job.kind === 'flashcards_only' && (
          <div className="mt-5 flex items-center gap-2 rounded-xl border border-indigo-100 bg-indigo-50/60 px-4 py-2.5 text-xs text-indigo-900">
            <Sparkles className="h-4 w-4 shrink-0 text-indigo-600" aria-hidden="true" />
            Reusing saved transcript and chapters — skipping transcription.
          </div>
        )}

        <ol className="mt-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-3" aria-label="Pipeline stages">
          {stages.map((stage, index) => {
            const isDone = succeeded || (currentIndex >= 0 && index < currentIndex);
            const isCurrent = active && index === currentIndex;
            const isSkipped = job.kind === 'flashcards_only' && stage.key !== 'generating_flashcards' && stage.key !== 'exporting';
            const isFailedStage = (job.status === 'failed' || job.status === 'interrupted') && index === currentIndex;
            return (
              <li
                key={stage.key}
                aria-current={isCurrent ? 'step' : undefined}
                className={`flex items-center gap-2.5 rounded-xl border px-3 py-2.5 text-sm ${
                  isCurrent
                    ? 'border-indigo-200 bg-indigo-50/70 text-indigo-900'
                    : isDone && !isSkipped
                      ? 'border-teal-200/80 bg-teal-50/50 text-teal-900'
                      : isFailedStage
                        ? 'border-rose-200 bg-rose-50/60 text-rose-900'
                        : 'border-slate-200/70 bg-white text-slate-400'
                }`}
              >
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                    isCurrent
                      ? 'bg-indigo-600 text-white'
                      : isDone && !isSkipped
                        ? 'bg-teal-600 text-white'
                        : isFailedStage
                          ? 'bg-rose-600 text-white'
                          : 'bg-slate-100 text-slate-400'
                  }`}
                >
                  {isCurrent ? (
                    <Spinner className="h-3.5 w-3.5" />
                  ) : isDone && !isSkipped ? (
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    index + 1
                  )}
                </span>
                <span className="min-w-0 truncate font-medium">{stage.label}</span>
              </li>
            );
          })}
        </ol>

        {active && (
          <div className="mt-6 flex justify-end border-t border-slate-100 pt-5">
            <Button variant="secondary" onClick={onCancel} disabled={cancelPending}>
              {cancelPending ? <Spinner /> : <CircleSlash className="h-4 w-4" aria-hidden="true" />}
              Cancel job
            </Button>
          </div>
        )}
      </Card>

      {failure && (
        <Card className="border-amber-200/80 bg-amber-50/40 p-6 sm:p-8">
          <div className="flex items-start gap-3">
            <div
              className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                job.status === 'failed'
                  ? 'bg-rose-100 text-rose-700'
                  : 'bg-amber-100 text-amber-700'
              }`}
            >
              {job.status === 'failed' ? (
                <XCircle className="h-5 w-5" aria-hidden="true" />
              ) : (
                <AlertTriangle className="h-5 w-5" aria-hidden="true" />
              )}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold text-slate-900">{failure.title}</h3>
                {job.error?.code && <Badge tone="rose">{job.error.code}</Badge>}
              </div>
              <p className="mt-2 text-sm leading-relaxed text-slate-700">
                {job.error?.message || failure.fallback}
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                <Button onClick={onRetry} disabled={!canRetry}>
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  Retry same settings
                </Button>
                <Button variant="secondary" onClick={onNewUpload}>
                  <UploadCloud className="h-4 w-4" aria-hidden="true" />
                  Start new upload
                </Button>
              </div>
              {!canRetry && (
                <p className="mt-2.5 text-xs text-slate-600">
                  The original file is no longer available in this tab — re-upload it to retry.
                </p>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
