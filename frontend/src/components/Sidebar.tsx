import { BookOpen, Clock, FileAudio, Plus, X } from 'lucide-react';
import type { JobSummary } from '../types';
import { formatDateTime, formatDuration } from '../lib/format';
import { isActiveStatus } from '../lib/jobHelpers';
import { Button, StatusPill } from './ui';

interface SidebarProps {
  jobs: JobSummary[];
  selectedJobId: string | null;
  onSelectJob: (jobId: string) => void;
  onNewSession: () => void;
  getCardCount: (jobId: string) => number | null;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  mockMode: boolean;
}

function SidebarContent({
  jobs,
  selectedJobId,
  onSelectJob,
  onNewSession,
  getCardCount,
  mockMode,
}: Omit<SidebarProps, 'mobileOpen' | 'onCloseMobile'>) {
  return (
    <div className="flex h-full flex-col bg-slate-900 text-slate-100">
      <div className="flex items-center gap-3 border-b border-slate-800 px-5 py-5">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-500/20 text-indigo-300 ring-1 ring-inset ring-indigo-400/30">
          <BookOpen className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <div className="text-base font-semibold tracking-tight text-white">LectureIO</div>
          <div className="text-xs text-slate-400">Study studio</div>
        </div>
      </div>

      <div className="px-4 pt-5">
        <Button
          onClick={onNewSession}
          className="w-full justify-center bg-indigo-500 hover:bg-indigo-400"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          New study session
        </Button>
      </div>

      <div className="mt-6 flex min-h-0 flex-1 flex-col px-4 pb-4">
        <div className="flex items-center justify-between px-1 pb-2">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Recent sessions
          </h2>
          <span className="text-[11px] text-slate-500">{jobs.length}</span>
        </div>

        <div className="min-h-0 flex-1 space-y-1.5 overflow-y-auto pr-1">
          {jobs.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-700 px-3 py-4 text-xs leading-relaxed text-slate-400">
              Your generated study packs will appear here.
            </p>
          ) : (
            jobs.map((job) => {
              const selected = job.job_id === selectedJobId;
              const cardCount = getCardCount(job.job_id);
              return (
                <button
                  key={job.job_id}
                  type="button"
                  onClick={() => onSelectJob(job.job_id)}
                  aria-current={selected ? 'true' : undefined}
                  className={`w-full rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400 ${
                    selected
                      ? 'bg-slate-800 ring-1 ring-inset ring-indigo-400/40'
                      : 'hover:bg-slate-800/60'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <FileAudio
                      className={`h-3.5 w-3.5 shrink-0 ${isActiveStatus(job.status) ? 'text-indigo-300' : 'text-slate-500'}`}
                      aria-hidden="true"
                    />
                    <span className="truncate text-sm font-medium text-slate-100">
                      {job.source?.filename || 'Untitled session'}
                    </span>
                    {isActiveStatus(job.status) && (
                      <span
                        className="h-2 w-2 shrink-0 rounded-full bg-indigo-400 motion-safe:animate-pulse"
                        aria-label="In progress"
                      />
                    )}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-slate-400">
                    <StatusPill status={job.status} />
                    {typeof job.source?.duration_sec === 'number' && (
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        {formatDuration(job.source.duration_sec)}
                      </span>
                    )}
                    {cardCount !== null && (
                      <span className="text-teal-300">{cardCount} cards</span>
                    )}
                  </div>
                  <div className="mt-1 text-[11px] text-slate-500">
                    {formatDateTime(job.created_at)}
                    {job.kind === 'flashcards_only' ? ' · Regenerated' : ''}
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      <div className="border-t border-slate-800 px-5 py-3 text-[11px] text-slate-500">
        {mockMode ? 'Preview mode · simulated pipeline' : 'Local-first lecture processing'}
      </div>
    </div>
  );
}

export function Sidebar(props: SidebarProps) {
  return (
    <>
      <aside className="hidden w-72 shrink-0 lg:block">
        <div className="sticky top-0 h-screen">
          <SidebarContent {...props} />
        </div>
      </aside>

      {props.mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-slate-950/60"
            onClick={props.onCloseMobile}
            aria-hidden="true"
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Session navigation"
            className="absolute inset-y-0 left-0 w-80 max-w-[85vw] shadow-2xl"
          >
            <button
              type="button"
              onClick={props.onCloseMobile}
              aria-label="Close navigation"
              className="absolute right-3 top-3 z-10 rounded-lg p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
            <SidebarContent {...props} />
          </div>
        </div>
      )}
    </>
  );
}
