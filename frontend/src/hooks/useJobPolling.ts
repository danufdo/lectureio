import { useEffect, useRef } from 'react';
import type { JobResponse } from '../types';

interface UseJobPollingOptions {
  jobId: string | null;
  active: boolean;
  fetchJob: (jobId: string) => Promise<JobResponse>;
  onJob: (job: JobResponse) => void;
  onError?: (error: unknown) => void;
  intervalMs?: number;
}

/**
 * Polls an active job while ignoring stale/out-of-order responses and
 * stopping cleanly when the selected job changes or becomes terminal.
 */
export function useJobPolling({
  jobId,
  active,
  fetchJob,
  onJob,
  onError,
  intervalMs = 850,
}: UseJobPollingOptions): void {
  const selectedIdRef = useRef<string | null>(jobId);
  selectedIdRef.current = jobId;
  const generationRef = useRef(0);
  const onJobRef = useRef(onJob);
  onJobRef.current = onJob;
  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;
  const fetchJobRef = useRef(fetchJob);
  fetchJobRef.current = fetchJob;

  useEffect(() => {
    if (!active || !jobId) return;

    let cancelled = false;
    const poll = async () => {
      const generation = ++generationRef.current;
      const requestedId = jobId;
      try {
        const job = await fetchJobRef.current(requestedId);
        if (
          cancelled ||
          generation < generationRef.current ||
          selectedIdRef.current !== requestedId ||
          job.job_id !== requestedId
        ) {
          return;
        }
        onJobRef.current(job);
      } catch (error) {
        if (!cancelled && generation === generationRef.current) {
          onErrorRef.current?.(error);
        }
      }
    };

    const timer = window.setInterval(poll, intervalMs);
    return () => {
      cancelled = true;
      generationRef.current += 1;
      window.clearInterval(timer);
    };
  }, [jobId, active, intervalMs]);
}
