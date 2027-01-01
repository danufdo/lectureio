import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useJobPolling } from './useJobPolling';
import { makeJob } from '../test/fixtures';

describe('useJobPolling', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('polls active jobs, delivers updates, and stops when inactive or unmounted', async () => {
    const onJob = vi.fn();
    const fetchJob = vi.fn().mockResolvedValue(makeJob({ job_id: 'job-1', status: 'running', progress: 0.4 }));
    const { rerender, unmount } = renderHook(
      ({ jobId, active }) => useJobPolling({ jobId, active, fetchJob, onJob, intervalMs: 850 }),
      { initialProps: { jobId: 'job-1' as string | null, active: true } },
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(850);
    });
    expect(fetchJob).toHaveBeenCalledTimes(1);
    expect(onJob).toHaveBeenCalledWith(expect.objectContaining({ progress: 0.4 }));

    rerender({ jobId: 'job-1', active: false });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    expect(fetchJob).toHaveBeenCalledTimes(1);

    rerender({ jobId: 'job-1', active: true });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(850);
    });
    expect(fetchJob).toHaveBeenCalledTimes(2);

    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    expect(fetchJob).toHaveBeenCalledTimes(2);
  });

  it('ignores stale poll responses after switching selected job', async () => {
    let resolveOld: ((job: ReturnType<typeof makeJob>) => void) | null = null;
    const onJob = vi.fn();
    const fetchJob = vi.fn((id: string) => {
      if (id === 'job-1') {
        return new Promise<ReturnType<typeof makeJob>>((resolve) => {
          resolveOld = resolve;
        });
      }
      return Promise.resolve(makeJob({ job_id: 'job-2', status: 'running' }));
    });

    const { rerender } = renderHook(
      ({ jobId }) => useJobPolling({ jobId, active: true, fetchJob, onJob, intervalMs: 850 }),
      { initialProps: { jobId: 'job-1' as string | null } },
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(850);
    });
    rerender({ jobId: 'job-2' });
    await act(async () => {
      resolveOld?.(makeJob({ job_id: 'job-1', status: 'succeeded' }));
    });

    expect(onJob).not.toHaveBeenCalledWith(expect.objectContaining({ job_id: 'job-1' }));
  });
});
