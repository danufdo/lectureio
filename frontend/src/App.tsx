import { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, Menu, WifiOff } from 'lucide-react';
import {
  cancelJob,
  createJob,
  getHealth,
  getJob,
  listJobs,
  regenerateFlashcards,
} from './lib/api';
import {
  countCards,
  isActiveStatus,
  mergeJobIntoList,
} from './lib/jobHelpers';
import { useJobPolling } from './hooks/useJobPolling';
import { InputPanel } from './components/InputPanel';
import { JobProgress } from './components/JobProgress';
import { PreviewBanner } from './components/PreviewBanner';
import { ResultsStudio } from './components/ResultsStudio';
import { Sidebar } from './components/Sidebar';
import { DEFAULT_SETTINGS, type HealthResponse, type JobResponse, type JobSettings, type JobSummary, type RegenerateFlashcardsRequest } from './types';

function toMessage(error: unknown): string {
  return error instanceof Error && error.message
    ? error.message
    : 'Something went wrong. Please try again.';
}

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [selectedJob, setSelectedJob] = useState<JobResponse | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [activeFile, setActiveFile] = useState<File | null>(null);
  const [settings, setSettings] = useState<JobSettings>(DEFAULT_SETTINGS);
  const [createPending, setCreatePending] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [cancelPending, setCancelPending] = useState(false);
  const [regeneratePending, setRegeneratePending] = useState(false);
  const [regenerateError, setRegenerateError] = useState<string | null>(null);
  const [recordingActive, setRecordingActive] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [cardCounts, setCardCounts] = useState<Record<string, number>>({});
  const selectedIdRef = useRef<string | null>(null);

  const refreshJobs = useCallback(async () => {
    try {
      const response = await listJobs(20);
      setJobs(Array.isArray(response.jobs) ? response.jobs : []);
    } catch {
      // Non-blocking: sidebar history is best-effort.
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((value) => {
        if (!cancelled) setHealth(value);
      })
      .catch((error) => {
        if (!cancelled) setHealthError(toMessage(error));
      });
    void refreshJobs();
    return () => {
      cancelled = true;
    };
  }, [refreshJobs]);

  const applyJob = useCallback((job: JobResponse) => {
    if (selectedIdRef.current !== job.job_id) return;
    setSelectedJob(job);
    setJobs((previous) => mergeJobIntoList(previous, job));
    if (job.result) {
      setCardCounts((previous) => ({ ...previous, [job.job_id]: countCards(job.result) }));
    }
  }, []);

  useJobPolling({
    jobId: selectedJobId,
    active: isActiveStatus(selectedJob?.status),
    fetchJob: getJob,
    onJob: applyJob,
  });

  const hasActiveJobs = jobs.some((job) => isActiveStatus(job.status));
  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(() => {
      void refreshJobs();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs, refreshJobs]);

  const terminalKey =
    selectedJob && !isActiveStatus(selectedJob.status)
      ? `${selectedJob.job_id}:${selectedJob.status}`
      : null;
  useEffect(() => {
    if (terminalKey) void refreshJobs();
  }, [terminalKey, refreshJobs]);

  const selectJob = useCallback(
    async (jobId: string) => {
      selectedIdRef.current = jobId;
      setSelectedJobId(jobId);
      setSelectedJob(null);
      setCreateError(null);
      setRegenerateError(null);
      setMobileNavOpen(false);
      try {
        const job = await getJob(jobId);
        if (selectedIdRef.current === jobId) applyJob(job);
      } catch (error) {
        if (selectedIdRef.current === jobId) {
          setCreateError(toMessage(error));
          selectedIdRef.current = null;
          setSelectedJobId(null);
          setSelectedJob(null);
        }
      }
    },
    [applyJob],
  );

  const submitCreate = useCallback(
    async (candidate: File, overrideSettings?: JobSettings) => {
      setCreatePending(true);
      setCreateError(null);
      setNotice(null);
      try {
        const job = await createJob(candidate, overrideSettings ?? settings);
        setActiveFile(candidate);
        selectedIdRef.current = job.job_id;
        setSelectedJobId(job.job_id);
        setSelectedJob(job);
        setJobs((previous) => mergeJobIntoList(previous, job));
        if (job.result) {
          setCardCounts((previous) => ({ ...previous, [job.job_id]: countCards(job.result) }));
        }
      } catch (error) {
        setCreateError(toMessage(error));
      } finally {
        setCreatePending(false);
      }
    },
    [settings],
  );

  const handleNewSession = useCallback(() => {
    selectedIdRef.current = null;
    setSelectedJobId(null);
    setSelectedJob(null);
    setActiveFile(null);
    setFile(null);
    setCreateError(null);
    setRegenerateError(null);
    setNotice(null);
    setMobileNavOpen(false);
    window.scrollTo?.({ top: 0, behavior: 'smooth' });
  }, []);

  const handleCancel = async () => {
    if (!selectedJob) return;
    setCancelPending(true);
    try {
      const job = await cancelJob(selectedJob.job_id);
      applyJob(job);
      await refreshJobs();
    } catch (error) {
      setCreateError(toMessage(error));
    } finally {
      setCancelPending(false);
    }
  };

  const handleRegenerate = async (request: RegenerateFlashcardsRequest) => {
    if (!selectedJob) return;
    setRegeneratePending(true);
    setRegenerateError(null);
    try {
      const child = await regenerateFlashcards(selectedJob.job_id, request);
      selectedIdRef.current = child.job_id;
      setSelectedJobId(child.job_id);
      setSelectedJob(child);
      setJobs((previous) => mergeJobIntoList(previous, child));
      if (child.result) {
        setCardCounts((previous) => ({ ...previous, [child.job_id]: countCards(child.result) }));
      }
      await refreshJobs();
    } catch (error) {
      setRegenerateError(toMessage(error));
    } finally {
      setRegeneratePending(false);
    }
  };

  const getCardCount = useCallback((jobId: string) => cardCounts[jobId] ?? null, [cardCounts]);

  const showResults = selectedJob?.status === 'succeeded';
  const showProgress = selectedJob && !showResults;

  return (
    <div className="flex min-h-screen bg-paper">
      <Sidebar
        jobs={jobs}
        selectedJobId={selectedJobId}
        onSelectJob={(id) => void selectJob(id)}
        onNewSession={handleNewSession}
        getCardCount={getCardCount}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        mockMode={health?.mock_mode === true}
      />

      <main className="min-w-0 flex-1">
        <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            aria-label="Open session navigation"
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-indigo-600" aria-hidden="true" />
            <span className="text-sm font-semibold text-slate-900">LectureIO</span>
          </div>
          {health?.mock_mode && (
            <span className="ml-auto rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
              Preview
            </span>
          )}
        </div>

        <div className="mx-auto max-w-5xl space-y-5 px-4 py-6 sm:px-8 sm:py-8">
          <PreviewBanner mockMode={health?.mock_mode === true} />

          {healthError && (
            <div
              role="status"
              className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900"
            >
              <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
              {healthError}
            </div>
          )}

          {showResults && selectedJob ? (
            <ResultsStudio
              job={selectedJob}
              onRegenerate={(request) => void handleRegenerate(request)}
              regenerating={regeneratePending}
              regenerateError={regenerateError}
              onNewSession={handleNewSession}
            />
          ) : showProgress && selectedJob ? (
            <>
              <JobProgress
                job={selectedJob}
                onCancel={() => void handleCancel()}
                cancelPending={cancelPending}
                onRetry={() => {
                  if (activeFile) void submitCreate(activeFile, selectedJob.settings);
                }}
                canRetry={Boolean(activeFile)}
                onNewUpload={handleNewSession}
              />
              {selectedJob.status !== 'queued' && selectedJob.status !== 'running' && (
                <div className="pt-2">
                  <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">
                    Start a new session
                  </h2>
                  <InputPanel
                    file={file}
                    onFileChange={(next) => {
                      setFile(next);
                      setNotice(null);
                    }}
                    settings={settings}
                    onSettingsChange={setSettings}
                    onSubmit={() => {
                      if (file) void submitCreate(file);
                    }}
                    submitting={createPending}
                    submitError={createError}
                    recordingActive={recordingActive}
                    onRecordingActiveChange={setRecordingActive}
                    notice={notice}
                  />
                </div>
              )}
            </>
          ) : (
            <InputPanel
              file={file}
              onFileChange={(next) => {
                setFile(next);
                setNotice(null);
              }}
              settings={settings}
              onSettingsChange={setSettings}
              onSubmit={() => {
                if (file) void submitCreate(file);
              }}
              submitting={createPending}
              submitError={createError}
              recordingActive={recordingActive}
              onRecordingActiveChange={setRecordingActive}
              notice={notice}
            />
          )}
        </div>
      </main>
    </div>
  );
}
