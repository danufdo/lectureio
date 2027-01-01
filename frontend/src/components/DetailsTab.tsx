import { Download, FileJson, FileSpreadsheet, FileText, Info, RefreshCw } from 'lucide-react';
import { getExportUrl } from '../lib/api';
import { formatBytes, formatDateTime, formatDuration } from '../lib/format';
import type { ExportKind, JobResponse } from '../types';
import { Badge, Button, Card } from './ui';

interface DetailsTabProps {
  job: JobResponse;
  onOpenRegenerate: () => void;
}

const EXPORTS: Array<{
  kind: ExportKind;
  title: string;
  description: string;
  icon: typeof FileSpreadsheet;
}> = [
  {
    kind: 'anki.csv',
    title: 'Anki CSV',
    description: 'Headerless Q / A / tags rows ready for Anki import.',
    icon: FileSpreadsheet,
  },
  {
    kind: 'result.json',
    title: 'Full result JSON',
    description: 'Transcript, chapters, cards, diagnostics, models, and timings.',
    icon: FileJson,
  },
  {
    kind: 'transcript.txt',
    title: 'Transcript TXT',
    description: 'Plain text with [MM:SS] timestamps on every line.',
    icon: FileText,
  },
];

export function DetailsTab({ job, onOpenRegenerate }: DetailsTabProps) {
  const result = job.result;
  const settings = result?.settings ?? job.settings;
  const models = result?.models;
  const timings = Object.entries(result?.timings ?? {}).filter(([, value]) =>
    Number.isFinite(value),
  );
  const maxTiming = Math.max(0, ...timings.map(([, value]) => value));
  const baseName = (job.source?.filename || 'lectureio-session').replace(/\.[^.]+$/, '');

  return (
    <div className="space-y-5">
      <Card className="p-6">
        <h3 className="text-sm font-semibold text-slate-900">Downloads</h3>
        <p className="mt-1 text-xs text-slate-500">
          Export your study pack directly from the saved job artifacts.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {EXPORTS.map(({ kind, title, description, icon: Icon }) => (
            <a
              key={kind}
              href={getExportUrl(job.job_id, kind)}
              download={`${baseName}-${kind}`}
              className="group flex flex-col justify-between rounded-2xl border border-slate-200 bg-slate-50/60 p-4 transition-colors hover:border-indigo-300 hover:bg-indigo-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <div>
                <div className="flex items-center justify-between">
                  <Icon className="h-5 w-5 text-indigo-600" aria-hidden="true" />
                  <Download
                    className="h-4 w-4 text-slate-400 group-hover:text-indigo-600"
                    aria-hidden="true"
                  />
                </div>
                <div className="mt-3 text-sm font-semibold text-slate-900">{title}</div>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{description}</p>
              </div>
              <span className="mt-3 font-mono text-[11px] text-indigo-700">{kind}</span>
            </a>
          ))}
        </div>
        <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-slate-500">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          Anki import hint: the CSV has no header row — field 1 is the question, field 2 is the
          answer, and field 3 contains tags. Choose “Fields separated by comma” in Anki.
        </p>
        <div className="mt-5 border-t border-slate-100 pt-4">
          <Button variant="secondary" onClick={onOpenRegenerate}>
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Regenerate flashcards
          </Button>
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-6">
          <h3 className="text-sm font-semibold text-slate-900">Models</h3>
          {models ? (
            <dl className="mt-4 space-y-3">
              {(['asr', 'embedder', 'summarizer', 'flashcards'] as const).map((key) => (
                <div key={key} className="flex items-center justify-between gap-3 border-b border-slate-100 pb-2.5 last:border-0 last:pb-0">
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    {key}
                  </dt>
                  <dd className="break-all text-right font-mono text-xs text-slate-800">
                    {models[key] || '—'}
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="mt-3 text-sm text-slate-500">Model information is not available.</p>
          )}
        </Card>

        <Card className="p-6">
          <h3 className="text-sm font-semibold text-slate-900">Settings used</h3>
          <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2.5 text-sm">
            <div>
              <dt className="text-xs text-slate-500">Language</dt>
              <dd className="font-medium text-slate-800">{settings?.language ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Alpha</dt>
              <dd className="font-medium text-slate-800">{settings?.alpha ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Cards / chapter</dt>
              <dd className="font-medium text-slate-800">{settings?.cards_per_chapter ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Window</dt>
              <dd className="font-medium text-slate-800">{settings?.window ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Min chapter sentences</dt>
              <dd className="font-medium text-slate-800">
                {settings?.min_chapter_sentences ?? '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Min depth</dt>
              <dd className="font-medium text-slate-800">{settings?.min_depth ?? '—'}</dd>
            </div>
          </dl>
        </Card>
      </div>

      <Card className="p-6">
        <h3 className="text-sm font-semibold text-slate-900">Timings</h3>
        {timings.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">Timing details are not available.</p>
        ) : (
          <div className="mt-4 space-y-3">
            {timings.map(([name, seconds]) => (
              <div key={name} className="grid grid-cols-[minmax(110px,1fr)_2fr_auto] items-center gap-3 text-xs">
                <span className="truncate font-medium capitalize text-slate-700">
                  {name.replace(/_/g, ' ')}
                </span>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-indigo-500"
                    style={{ width: `${maxTiming > 0 ? Math.max(2, (seconds / maxTiming) * 100) : 0}%` }}
                  />
                </div>
                <span className="w-16 text-right font-mono tabular-nums text-slate-600">
                  {formatDuration(seconds)}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card className="p-6">
        <h3 className="text-sm font-semibold text-slate-900">Job metadata</h3>
        <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          {[
            ['Job ID', job.job_id],
            ['Kind', job.kind],
            ['Status', job.status],
            ['Stage', job.stage],
            ['Parent job', job.parent_job_id || '—'],
            ['Source file', job.source?.filename || '—'],
            ['Source size', formatBytes(job.source?.size_bytes)],
            ['Source duration', formatDuration(job.source?.duration_sec)],
            ['Created', formatDateTime(job.created_at)],
            ['Started', formatDateTime(job.started_at)],
            ['Finished', formatDateTime(job.finished_at)],
          ].map(([label, value]) => (
            <div key={label} className="flex flex-col gap-0.5 border-b border-slate-100 pb-2">
              <dt className="text-xs text-slate-500">{label}</dt>
              <dd className="break-all font-mono text-xs text-slate-800">{value}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Badge tone="slate">Wave 1</Badge>
          <span className="text-xs text-slate-500">
            Quality metrics have not yet been benchmarked for these models.
          </span>
        </div>
      </Card>
    </div>
  );
}
