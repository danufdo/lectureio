import { ACCEPTED_EXTENSIONS, MAX_UPLOAD_BYTES } from './api';

/** Formats seconds as MM:SS (or H:MM:SS for long recordings). */
export function formatTimestamp(seconds: number | null | undefined): string {
  if (!Number.isFinite(seconds) || (seconds ?? 0) < 0) return '00:00';
  const total = Math.floor(seconds as number);
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

/** Human-readable duration for headers and summaries. */
export function formatDuration(seconds: number | null | undefined): string {
  if (!Number.isFinite(seconds) || (seconds ?? 0) < 0) return '—';
  const total = Math.round(seconds as number);
  if (total < 60) return `${total}s`;
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) return secs ? `${hrs}h ${mins}m ${secs}s` : `${hrs}h ${mins}m`;
  return secs ? `${mins}m ${secs}s` : `${mins}m`;
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!Number.isFinite(bytes) || (bytes ?? 0) < 0) return '—';
  const value = bytes as number;
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB'];
  let scaled = value / 1024;
  let unit = 0;
  while (scaled >= 1024 && unit < units.length - 1) {
    scaled /= 1024;
    unit += 1;
  }
  return `${scaled.toFixed(scaled >= 10 || unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function formatTimestampedTranscript(lines: Array<{ start: number; text: string }>): string {
  return lines.map((line) => `[${formatTimestamp(line.start)}] ${line.text}`).join('\n');
}

export function getExtension(filename: string): string {
  const dot = filename.lastIndexOf('.');
  return dot >= 0 ? filename.slice(dot).toLowerCase() : '';
}

export function validateUploadFile(file: File): string | null {
  const ext = getExtension(file.name);
  if (!(ACCEPTED_EXTENSIONS as readonly string[]).includes(ext)) {
    return `Unsupported file type "${ext || 'no extension'}". Use one of: ${ACCEPTED_EXTENSIONS.join(', ')}.`;
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return `File is larger than the 200 MB limit (${formatBytes(file.size)}). Try a shorter or compressed recording.`;
  }
  return null;
}

export function clamp(value: number, min: number, max: number): number {
  if (!Number.isFinite(value)) return min;
  return Math.min(max, Math.max(min, value));
}

export function formatProgress(progress: number | null | undefined): number {
  const fraction = clamp(progress ?? 0, 0, 1);
  return Math.round(fraction * 100);
}

/** Compute elapsed milliseconds while respecting paused time. */
export function computeElapsedMs(
  accumulatedMs: number,
  segmentStartedAt: number | null,
  isPaused: boolean,
  now: number,
): number {
  const base = Number.isFinite(accumulatedMs) ? Math.max(0, accumulatedMs) : 0;
  if (isPaused || segmentStartedAt === null || !Number.isFinite(segmentStartedAt)) return base;
  return base + Math.max(0, now - segmentStartedAt);
}
