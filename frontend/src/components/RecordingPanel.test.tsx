import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { RecordingPanel } from './RecordingPanel';

class FakeMediaRecorder {
  static isTypeSupported = vi.fn((mime: string) => mime === 'audio/webm;codecs=opus');
  state: 'inactive' | 'recording' | 'paused' = 'inactive';
  mimeType: string;
  ondataavailable: ((event: BlobEvent) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: (() => void) | null = null;
  static instances: FakeMediaRecorder[] = [];

  constructor(_stream: MediaStream, options?: MediaRecorderOptions) {
    this.mimeType = options?.mimeType ?? 'audio/webm';
    FakeMediaRecorder.instances.push(this);
  }
  start() {
    this.state = 'recording';
  }
  pause() {
    this.state = 'paused';
  }
  resume() {
    this.state = 'recording';
  }
  stop() {
    this.state = 'inactive';
    this.ondataavailable?.({
      data: new Blob(['recorded-audio'], { type: this.mimeType }),
    } as BlobEvent);
    this.onstop?.();
  }
}

describe('RecordingPanel', () => {
  let track: { stop: ReturnType<typeof vi.fn> };
  let getUserMedia: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    FakeMediaRecorder.instances = [];
    track = { stop: vi.fn() };
    getUserMedia = vi.fn().mockResolvedValue({ getTracks: () => [track] });
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia },
    });
    vi.stubGlobal('MediaRecorder', FakeMediaRecorder);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('records, pauses without advancing the timer, stops, produces a File, and stops mic tracks', async () => {
    const onRecorded = vi.fn();
    const onActiveChange = vi.fn();
    render(
      <RecordingPanel
        onRecorded={onRecorded}
        onSwitchToUpload={vi.fn()}
        onActiveChange={onActiveChange}
      />,
    );

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /start recording/i }));
      await Promise.resolve();
    });
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true });
    expect(screen.getByText('Recording…')).toBeInTheDocument();
    expect(FakeMediaRecorder.instances[0].mimeType).toBe('audio/webm;codecs=opus');
    expect(onActiveChange).toHaveBeenLastCalledWith(true);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2200);
    });
    expect(screen.getByLabelText('Recording elapsed time')).toHaveTextContent('00:02');

    fireEvent.click(screen.getByRole('button', { name: /pause/i }));
    expect(screen.getByText('Paused')).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    expect(screen.getByLabelText('Recording elapsed time')).toHaveTextContent('00:02');

    fireEvent.click(screen.getByRole('button', { name: /resume/i }));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1200);
    });
    expect(screen.getByLabelText('Recording elapsed time')).toHaveTextContent('00:03');

    fireEvent.click(screen.getByRole('button', { name: /stop/i }));
    expect(onRecorded).toHaveBeenCalledTimes(1);
    const file = onRecorded.mock.calls[0][0] as File;
    expect(file.name).toMatch(/\.webm$/);
    expect(file.type).toBe('audio/webm;codecs=opus');
    expect(track.stop).toHaveBeenCalledTimes(1);
    expect(onActiveChange).toHaveBeenLastCalledWith(false);
  });

  it('stops tracks and discards audio when re-recording', async () => {
    const onRecorded = vi.fn();
    render(<RecordingPanel onRecorded={onRecorded} onSwitchToUpload={vi.fn()} onActiveChange={vi.fn()} />);
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /start recording/i }));
      await Promise.resolve();
    });
    fireEvent.click(screen.getByRole('button', { name: /discard & re-record/i }));
    expect(track.stop).toHaveBeenCalledTimes(1);
    expect(onRecorded).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: /start recording/i })).toBeInTheDocument();
  });

  it('stops microphone tracks on unmount', async () => {
    const { unmount } = render(
      <RecordingPanel onRecorded={vi.fn()} onSwitchToUpload={vi.fn()} onActiveChange={vi.fn()} />,
    );
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /start recording/i }));
      await Promise.resolve();
    });
    unmount();
    expect(track.stop).toHaveBeenCalledTimes(1);
  });

  it('shows actionable guidance when microphone permission is denied', async () => {
    getUserMedia.mockRejectedValueOnce(Object.assign(new Error('denied'), { name: 'NotAllowedError' }));
    render(<RecordingPanel onRecorded={vi.fn()} onSwitchToUpload={vi.fn()} onActiveChange={vi.fn()} />);
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /start recording/i }));
      await Promise.resolve();
    });
    expect(screen.getByRole('alert')).toHaveTextContent(/permission was denied/i);
    expect(screen.getByRole('button', { name: /switch to upload/i })).toBeInTheDocument();
  });
});
