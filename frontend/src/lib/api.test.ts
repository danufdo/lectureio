import { describe, expect, it } from 'vitest';
import {
  buildCreateJobForm,
  cancelJob,
  createJob,
  getAudioUrl,
  getExportUrl,
  getHealth,
  getJob,
  getReady,
  listJobs,
  parseApiError,
  regenerateFlashcards,
} from './api';
import { HEALTH_OK, SAMPLE_SETTINGS, makeJob } from '../test/fixtures';
import { installFetch, jsonResponse, requestPath } from '../test/mockFetch';

describe('API client', () => {
  it('posts multipart FormData with all contract fields and parses JobResponse', async () => {
    const job = makeJob({ job_id: 'abc-123' });
    const fetchMock = installFetch(() => jsonResponse(job, 202));
    const file = new File(['audio-bytes'], 'lecture.mp3', { type: 'audio/mpeg' });

    const result = await createJob(file, { ...SAMPLE_SETTINGS, cards_per_chapter: 5, alpha: 1.1 });

    expect(result.job_id).toBe('abc-123');
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(requestPath(url as RequestInfo)).toBe('/api/jobs');
    expect(init?.method).toBe('POST');
    expect(init?.body).toBeInstanceOf(FormData);
    const form = init?.body as FormData;
    expect((form.get('file') as File).name).toBe('lecture.mp3');
    expect(form.get('language')).toBe('english');
    expect(form.get('alpha')).toBe('1.1');
    expect(form.get('cards_per_chapter')).toBe('5');
    expect(form.get('window')).toBe('6');
    expect(form.get('min_chapter_sentences')).toBe('8');
    expect(form.get('min_depth')).toBe('0.05');
    expect([...form.keys()].sort()).toEqual([
      'alpha',
      'cards_per_chapter',
      'file',
      'language',
      'min_chapter_sentences',
      'min_depth',
      'window',
    ]);
  });

  it('buildCreateJobForm honors auto language and advanced settings', () => {
    const form = buildCreateJobForm(new File(['x'], 'a.wav'), {
      language: 'auto',
      alpha: 0,
      cards_per_chapter: 1,
      window: 20,
      min_chapter_sentences: 60,
      min_depth: 1,
    });
    expect(form.get('language')).toBe('auto');
    expect(form.get('window')).toBe('20');
    expect(form.get('min_chapter_sentences')).toBe('60');
    expect(form.get('min_depth')).toBe('1');
  });

  it('parses FastAPI string, object, and 422 array details into readable errors', async () => {
    const stringError = await parseApiError(jsonResponse({ detail: 'File too large' }, 413));
    expect(stringError.message).toBe('File too large');

    const objectError = await parseApiError(
      jsonResponse({ detail: { message: 'Unsupported media type: .exe' } }, 400),
    );
    expect(objectError.message).toContain('Unsupported media type');

    const arrayError = await parseApiError(
      jsonResponse(
        {
          detail: [
            { loc: ['body', 'alpha'], msg: 'Input should be less than or equal to 1.5' },
            { loc: ['body', 'window'], msg: 'Input should be greater than or equal to 3' },
          ],
        },
        422,
      ),
    );
    expect(arrayError.message).toContain('body > alpha: Input should be less than or equal to 1.5');
    expect(arrayError.message).toContain('body > window');

    const emptyError = await parseApiError(new Response('', { status: 500, statusText: 'Server Error' }));
    expect(emptyError.message).toContain('500');
  });

  it('returns a friendly message on network failure', async () => {
    installFetch(() => Promise.reject(new TypeError('Failed to fetch')));
    await expect(getHealth()).rejects.toThrow(/Could not reach the LectureIO server/);
  });

  it('builds audio and export URLs and encodes job ids', () => {
    expect(getAudioUrl('job/1')).toBe('/api/jobs/job%2F1/audio');
    expect(getExportUrl('job-9', 'anki.csv')).toBe('/api/jobs/job-9/export/anki.csv');
    expect(getExportUrl('job-9', 'result.json')).toBe('/api/jobs/job-9/export/result.json');
    expect(getExportUrl('job-9', 'transcript.txt')).toBe('/api/jobs/job-9/export/transcript.txt');
  });

  it('calls health, ready, list, get, cancel, and regenerate endpoints correctly', async () => {
    const fetchMock = installFetch((input) => {
      const path = requestPath(input);
      if (path === '/api/health') return jsonResponse(HEALTH_OK);
      if (path === '/api/ready') return jsonResponse({ ready: true, models_loaded: false, mock_mode: false, detail: 'ok' });
      if (path === '/api/jobs?limit=20') return jsonResponse({ jobs: [] });
      if (path === '/api/jobs/job-1/cancel') return jsonResponse(makeJob({ status: 'cancelled' }));
      if (path === '/api/jobs/job-1/flashcards/regenerate') {
        return jsonResponse(makeJob({ job_id: 'child-1', kind: 'flashcards_only', parent_job_id: 'job-1' }), 202);
      }
      if (path === '/api/jobs/job-1') return jsonResponse(makeJob({ job_id: 'job-1' }));
      return jsonResponse({ detail: 'Not found' }, 404);
    });

    await expect(getHealth()).resolves.toEqual(HEALTH_OK);
    await expect(getReady()).resolves.toMatchObject({ ready: true });
    await expect(listJobs()).resolves.toEqual({ jobs: [] });
    await expect(getJob('job-1')).resolves.toMatchObject({ job_id: 'job-1' });
    await expect(cancelJob('job-1')).resolves.toMatchObject({ status: 'cancelled' });

    const child = await regenerateFlashcards('job-1', {
      cards_per_chapter: 4,
      filter_profile: 'relaxed',
    });
    expect(child.parent_job_id).toBe('job-1');
    const regenCall = fetchMock.mock.calls.find((call) =>
      requestPath(call[0]).endsWith('/flashcards/regenerate'),
    );
    expect(regenCall?.[1]?.method).toBe('POST');
    expect(JSON.parse(regenCall?.[1]?.body as string)).toEqual({
      cards_per_chapter: 4,
      filter_profile: 'relaxed',
    });
  });
});
