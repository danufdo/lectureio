/** Pure helpers for browser microphone recording. */

export const PREFERRED_MIME_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4',
  'audio/ogg;codecs=opus',
] as const;

export type MimeChecker = (mimeType: string) => boolean;

/** Returns the first supported MIME type, or undefined to let the browser choose. */
export function selectRecordingMime(isTypeSupported?: MimeChecker): string | undefined {
  if (!isTypeSupported) return undefined;
  for (const mime of PREFERRED_MIME_TYPES) {
    try {
      if (isTypeSupported(mime)) return mime;
    } catch {
      // Ignore engines that throw for unknown MIME strings.
    }
  }
  return undefined;
}

export function extensionForMime(mime: string | undefined): string {
  const normalized = (mime ?? '').toLowerCase();
  if (normalized.includes('mp4')) return '.mp4';
  if (normalized.includes('ogg')) return '.ogg';
  return '.webm';
}

export function buildRecordedFile(
  blob: Blob,
  mime: string | undefined,
  baseName = 'lecture-recording',
): File {
  const type = mime || blob.type || 'audio/webm';
  const extension = extensionForMime(type);
  const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
  return new File([blob], `${baseName}-${timestamp}${extension}`, {
    type,
    lastModified: Date.now(),
  });
}

export function isRecordingSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof navigator !== 'undefined' &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof window.MediaRecorder !== 'undefined'
  );
}

/** Stop every track on a MediaStream (safe to call multiple times). */
export function stopStreamTracks(stream: MediaStream | null | undefined): void {
  if (!stream) return;
  for (const track of stream.getTracks()) {
    try {
      track.stop();
    } catch {
      // Best effort cleanup.
    }
  }
}
