import { describe, expect, it, vi } from 'vitest';
import {
  PREFERRED_MIME_TYPES,
  buildRecordedFile,
  extensionForMime,
  isRecordingSupported,
  selectRecordingMime,
  stopStreamTracks,
} from './recording';
import {
  computeElapsedMs,
  formatBytes,
  formatDuration,
  formatTimestamp,
  getExtension,
  validateUploadFile,
} from './format';

describe('recording helpers', () => {
  it('prefers opus in webm and falls back through the MIME list', () => {
    expect(selectRecordingMime(() => true)).toBe(PREFERRED_MIME_TYPES[0]);
    expect(selectRecordingMime((mime) => mime === 'audio/webm')).toBe('audio/webm');
    expect(selectRecordingMime((mime) => mime === 'audio/mp4')).toBe('audio/mp4');
    expect(selectRecordingMime((mime) => mime === 'audio/ogg;codecs=opus')).toBe(
      'audio/ogg;codecs=opus',
    );
    expect(selectRecordingMime(() => false)).toBeUndefined();
    expect(selectRecordingMime()).toBeUndefined();
    expect(
      selectRecordingMime(() => {
        throw new Error('unsupported query');
      }),
    ).toBeUndefined();
  });

  it('derives the file extension from the selected MIME type', () => {
    expect(extensionForMime('audio/webm;codecs=opus')).toBe('.webm');
    expect(extensionForMime('audio/mp4')).toBe('.mp4');
    expect(extensionForMime('AUDIO/OGG;CODECS=OPUS')).toBe('.ogg');
    expect(extensionForMime(undefined)).toBe('.webm');
  });

  it('builds a File with correct type and extension', () => {
    const blob = new Blob(['audio-data'], { type: 'audio/webm;codecs=opus' });
    const file = buildRecordedFile(blob, 'audio/webm;codecs=opus', 'lecture-test');
    expect(file.name).toMatch(/^lecture-test-.*\.webm$/);
    expect(file.type).toBe('audio/webm;codecs=opus');
    expect(file.size).toBe(blob.size);
    expect(validateUploadFile(file)).toBeNull();

    const mp4 = buildRecordedFile(new Blob(['x']), 'audio/mp4');
    expect(mp4.name).toMatch(/\.mp4$/);
  });

  it('stops all microphone tracks', () => {
    const first = { stop: vi.fn() };
    const second = { stop: vi.fn() };
    stopStreamTracks({ getTracks: () => [first, second] } as unknown as MediaStream);
    expect(first.stop).toHaveBeenCalledTimes(1);
    expect(second.stop).toHaveBeenCalledTimes(1);
    stopStreamTracks(null);
  });

  it('reports MediaRecorder/getUserMedia support', () => {
    expect(typeof isRecordingSupported()).toBe('boolean');
  });
});

describe('format & validation utilities', () => {
  it('formats timestamps, durations, and bytes', () => {
    expect(formatTimestamp(0)).toBe('00:00');
    expect(formatTimestamp(92.4)).toBe('01:32');
    expect(formatTimestamp(3661)).toBe('1:01:01');
    expect(formatTimestamp(null)).toBe('00:00');
    expect(formatDuration(42.4)).toBe('42s');
    expect(formatDuration(180)).toBe('3m');
    expect(formatDuration(3725)).toBe('1h 2m 5s');
    expect(formatBytes(1024 * 1024 * 1.5)).toBe('1.5 MB');
    expect(getExtension('LECTURE.MP3')).toBe('.mp3');
  });

  it('validates extension and 200 MB limit', () => {
    expect(validateUploadFile(new File(['x'], 'class.wav'))).toBeNull();
    expect(validateUploadFile(new File(['x'], 'class.MP4'))).toBeNull();
    expect(validateUploadFile(new File(['x'], 'notes.pdf'))).toMatch(/Unsupported file type/);
    const huge = new File(['x'], 'huge.mp3');
    Object.defineProperty(huge, 'size', { value: 201 * 1024 * 1024 });
    expect(validateUploadFile(huge)).toMatch(/200 MB/);
  });

  it('does not advance the timer while paused', () => {
    expect(computeElapsedMs(1000, 5000, false, 8000)).toBe(4000);
    expect(computeElapsedMs(4000, null, true, 12000)).toBe(4000);
    expect(computeElapsedMs(4000, null, false, 12000)).toBe(4000);
  });
});
