import type {
  ExportKind,
  HealthResponse,
  JobListResponse,
  JobResponse,
  JobSettings,
  ReadyResponse,
  RegenerateFlashcardsRequest,
} from '../types';

/** Same-origin by default so FastAPI static hosting works on one origin. */
export const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '');

export const ACCEPTED_EXTENSIONS = [
  '.wav',
  '.mp3',
  '.m4a',
  '.mp4',
  '.webm',
  '.ogg',
  '.opus',
  '.flac',
  '.aac',
] as const;

export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024;

export function apiUrl(path: string): string {
  return `${API_BASE}${path.startsWith('/') ? path : `/${path}`}`;
}

export function getAudioUrl(jobId: string): string {
  return apiUrl(`/api/jobs/${encodeURIComponent(jobId)}/audio`);
}

export function getExportUrl(jobId: string, kind: ExportKind): string {
  return apiUrl(`/api/jobs/${encodeURIComponent(jobId)}/export/${kind}`);
}

export function buildCreateJobForm(file: File, settings: JobSettings): FormData {
  const form = new FormData();
  form.append('file', file, file.name);
  form.append('language', settings.language);
  form.append('alpha', String(settings.alpha));
  form.append('cards_per_chapter', String(settings.cards_per_chapter));
  form.append('window', String(settings.window));
  form.append('min_chapter_sentences', String(settings.min_chapter_sentences));
  form.append('min_depth', String(settings.min_depth));
  return form;
}

function messageFromDetail(detail: unknown): string | null {
  if (typeof detail === 'string') {
    const trimmed = detail.trim();
    return trimmed ? trimmed : null;
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const record = item as Record<string, unknown>;
          const loc = Array.isArray(record.loc) ? record.loc.join(' > ') : '';
          const msg = typeof record.msg === 'string' ? record.msg : null;
          if (msg && loc) return `${loc}: ${msg}`;
          if (msg) return msg;
        }
        return null;
      })
      .filter((value): value is string => Boolean(value));
    return messages.length ? messages.join('; ') : null;
  }
  if (detail && typeof detail === 'object') {
    const record = detail as Record<string, unknown>;
    if (typeof record.message === 'string' && record.message.trim()) return record.message.trim();
    if (typeof record.detail === 'string' && record.detail.trim()) return record.detail.trim();
    try {
      const json = JSON.stringify(record);
      return json && json !== '{}' ? json : null;
    } catch {
      return null;
    }
  }
  return null;
}

export async function parseApiError(response: Response): Promise<Error> {
  let bodyText = '';
  try {
    bodyText = await response.text();
  } catch {
    bodyText = '';
  }

  let payload: unknown = null;
  if (bodyText) {
    try {
      payload = JSON.parse(bodyText);
    } catch {
      payload = null;
    }
  }

  const detail =
    payload && typeof payload === 'object' && 'detail' in payload
      ? (payload as Record<string, unknown>).detail
      : payload;

  const parsed = messageFromDetail(detail);
  if (parsed) return new Error(parsed);
  if (bodyText.trim() && !payload) return new Error(bodyText.trim().slice(0, 300));
  return new Error(`Request failed with status ${response.status} (${response.statusText || 'error'}).`);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), init);
  } catch {
    throw new Error(
      'Could not reach the LectureIO server. Check that the backend is running, then try again.',
    );
  }
  if (!response.ok) {
    throw await parseApiError(response);
  }
  try {
    return (await response.json()) as T;
  } catch {
    throw new Error('The server returned an invalid response. Please try again.');
  }
}

export function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/api/health');
}

export function getReady(): Promise<ReadyResponse> {
  return request<ReadyResponse>('/api/ready');
}

export function listJobs(limit = 20): Promise<JobListResponse> {
  const clamped = Math.min(100, Math.max(1, Math.round(limit)));
  return request<JobListResponse>(`/api/jobs?limit=${clamped}`);
}

export function getJob(jobId: string): Promise<JobResponse> {
  return request<JobResponse>(`/api/jobs/${encodeURIComponent(jobId)}`);
}

export function createJob(file: File, settings: JobSettings): Promise<JobResponse> {
  return request<JobResponse>('/api/jobs', {
    method: 'POST',
    body: buildCreateJobForm(file, settings),
  });
}

export function cancelJob(jobId: string): Promise<JobResponse> {
  return request<JobResponse>(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: 'POST',
  });
}

export function regenerateFlashcards(
  jobId: string,
  body: RegenerateFlashcardsRequest = {},
): Promise<JobResponse> {
  return request<JobResponse>(
    `/api/jobs/${encodeURIComponent(jobId)}/flashcards/regenerate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    },
  );
}
