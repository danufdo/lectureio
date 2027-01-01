import { useCallback, useEffect, useRef, useState } from 'react';
import { Mic, Pause, Play, RotateCcw, Square, Trash2 } from 'lucide-react';
import { computeElapsedMs, formatTimestamp } from '../lib/format';
import {
  buildRecordedFile,
  isRecordingSupported,
  selectRecordingMime,
  stopStreamTracks,
} from '../lib/recording';
import { Button } from './ui';

type RecorderState = 'idle' | 'requesting' | 'recording' | 'paused' | 'stopped' | 'error';

interface RecordingPanelProps {
  onRecorded: (file: File) => void;
  onSwitchToUpload: () => void;
  onActiveChange: (active: boolean) => void;
}

export function RecordingPanel({
  onRecorded,
  onSwitchToUpload,
  onActiveChange,
}: RecordingPanelProps) {
  const [state, setState] = useState<RecorderState>('idle');
  const [error, setError] = useState<string | null>(null);
  const [elapsedMs, setElapsedMs] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const accumulatedMsRef = useRef(0);
  const segmentStartRef = useRef<number | null>(null);
  const unmountedRef = useRef(false);

  const supported = isRecordingSupported();

  const cleanup = useCallback((clearState: boolean) => {
    const recorder = recorderRef.current;
    if (recorder) {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      recorder.onerror = null;
      if (recorder.state !== 'inactive') {
        try {
          recorder.stop();
        } catch {
          // Ignore recorder shutdown errors.
        }
      }
    }
    recorderRef.current = null;
    stopStreamTracks(streamRef.current);
    streamRef.current = null;
    chunksRef.current = [];
    accumulatedMsRef.current = 0;
    segmentStartRef.current = null;
    if (clearState && !unmountedRef.current) {
      setElapsedMs(0);
    }
  }, []);

  useEffect(() => {
    unmountedRef.current = false;
    return () => {
      unmountedRef.current = true;
      cleanup(false);
      onActiveChange(false);
    };
  }, [cleanup, onActiveChange]);

  useEffect(() => {
    onActiveChange(state === 'requesting' || state === 'recording' || state === 'paused');
  }, [state, onActiveChange]);

  useEffect(() => {
    if (state !== 'recording') return;
    const timer = window.setInterval(() => {
      setElapsedMs(
        computeElapsedMs(accumulatedMsRef.current, segmentStartRef.current, false, Date.now()),
      );
    }, 250);
    return () => window.clearInterval(timer);
  }, [state]);

  const start = async () => {
    if (!supported) {
      setError(
        'Microphone recording is not available in this browser. Upload an audio or video file instead.',
      );
      setState('error');
      return;
    }
    setError(null);
    setState('requesting');
    setElapsedMs(0);

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (cause) {
      const name = cause instanceof Error ? cause.name : '';
      const message =
        name === 'NotAllowedError' || name === 'PermissionDeniedError'
          ? 'Microphone permission was denied. Allow access in your browser settings, or upload a recording instead.'
          : name === 'NotFoundError'
            ? 'No microphone was found. Connect a microphone or upload an existing recording.'
            : 'Could not start microphone capture. Check browser permissions or upload a recording instead.';
      setError(message);
      setState('error');
      return;
    }

    if (unmountedRef.current) {
      stopStreamTracks(stream);
      return;
    }
    streamRef.current = stream;

    const supportedMime = selectRecordingMime(
      typeof MediaRecorder.isTypeSupported === 'function'
        ? (mime) => MediaRecorder.isTypeSupported(mime)
        : undefined,
    );

    let recorder: MediaRecorder;
    try {
      recorder = supportedMime
        ? new MediaRecorder(stream, { mimeType: supportedMime })
        : new MediaRecorder(stream);
    } catch {
      stopStreamTracks(stream);
      streamRef.current = null;
      setError('This browser could not start the selected audio format. Try uploading a file instead.');
      setState('error');
      return;
    }

    const effectiveMime = recorder.mimeType || supportedMime;
    chunksRef.current = [];
    recorderRef.current = recorder;

    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) chunksRef.current.push(event.data);
    };
    recorder.onerror = () => {
      cleanup(true);
      if (!unmountedRef.current) {
        setError('Recording failed unexpectedly. You can re-record or upload a file.');
        setState('error');
      }
    };
    recorder.onstop = () => {
      const blob = new Blob(chunksRef.current, { type: effectiveMime || 'audio/webm' });
      chunksRef.current = [];
      stopStreamTracks(streamRef.current);
      streamRef.current = null;
      recorderRef.current = null;
      if (unmountedRef.current) return;
      if (blob.size > 0) {
        const file = buildRecordedFile(blob, effectiveMime);
        setElapsedMs(computeElapsedMs(accumulatedMsRef.current, segmentStartRef.current, true, Date.now()));
        accumulatedMsRef.current = 0;
        segmentStartRef.current = null;
        onRecorded(file);
        setState('stopped');
      } else {
        setError('No audio was captured. Try recording again or upload a file.');
        setState('error');
      }
    };

    try {
      recorder.start(250);
      accumulatedMsRef.current = 0;
      segmentStartRef.current = Date.now();
      setState('recording');
    } catch {
      cleanup(true);
      setError('Could not begin recording. Please upload a file instead.');
      setState('error');
    }
  };

  const pause = () => {
    const recorder = recorderRef.current;
    if (state !== 'recording' || !recorder) return;
    try {
      recorder.pause();
      accumulatedMsRef.current = computeElapsedMs(
        accumulatedMsRef.current,
        segmentStartRef.current,
        false,
        Date.now(),
      );
      segmentStartRef.current = null;
      setElapsedMs(accumulatedMsRef.current);
      setState('paused');
    } catch {
      setError('Could not pause this recording.');
    }
  };

  const resume = () => {
    const recorder = recorderRef.current;
    if (state !== 'paused' || !recorder) return;
    try {
      recorder.resume();
      segmentStartRef.current = Date.now();
      setState('recording');
    } catch {
      setError('Could not resume this recording.');
    }
  };

  const stop = () => {
    const recorder = recorderRef.current;
    if (!recorder || recorder.state === 'inactive') return;
    accumulatedMsRef.current = computeElapsedMs(
      accumulatedMsRef.current,
      segmentStartRef.current,
      state !== 'recording',
      Date.now(),
    );
    segmentStartRef.current = null;
    try {
      recorder.stop();
    } catch {
      cleanup(true);
      setError('Could not finalize this recording. Please try again.');
      setState('error');
    }
  };

  const discard = () => {
    cleanup(true);
    setError(null);
    setState('idle');
  };

  return (
    <div className="space-y-4">
      {!supported && (
        <div
          role="alert"
          className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900"
        >
          Microphone recording is unavailable here (a secure HTTPS connection and a supported browser
          are required). Use the Upload tab to add an audio or video file.
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </div>
      )}

      <div className="flex flex-col items-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/60 px-6 py-9 text-center">
        <div
          className={`flex h-16 w-16 items-center justify-center rounded-2xl ${
            state === 'recording'
              ? 'bg-rose-100 text-rose-600 ring-1 ring-inset ring-rose-200'
              : 'bg-indigo-50 text-indigo-600 ring-1 ring-inset ring-indigo-100'
          }`}
        >
          <Mic className="h-7 w-7" aria-hidden="true" />
        </div>

        <div className="mt-4 flex items-center gap-2">
          {state === 'recording' && (
            <span
              className="h-2.5 w-2.5 rounded-full bg-rose-500 motion-safe:animate-pulse"
              aria-hidden="true"
            />
          )}
          <span className="text-sm font-semibold text-slate-900">
            {state === 'recording'
              ? 'Recording…'
              : state === 'paused'
                ? 'Paused'
                : state === 'requesting'
                  ? 'Requesting microphone…'
                  : state === 'stopped'
                    ? 'Recording ready'
                    : 'Record your lecture'}
          </span>
        </div>

        <div
          className="mt-1 font-mono text-3xl font-semibold tabular-nums tracking-tight text-slate-800"
          aria-label="Recording elapsed time"
        >
          {formatTimestamp(elapsedMs / 1000)}
        </div>
        <p className="mt-2 max-w-sm text-xs text-slate-500">
          {state === 'stopped'
            ? 'Your clip is ready in the upload area — review it and generate a study pack.'
            : 'Your microphone audio stays on this device until you generate a study pack.'}
        </p>

        <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
          {(state === 'idle' || state === 'error' || state === 'stopped') && (
            <Button onClick={start} disabled={!supported}>
              <Mic className="h-4 w-4" aria-hidden="true" />
              {state === 'stopped' ? 'Record again' : 'Start recording'}
            </Button>
          )}
          {state === 'recording' && (
            <>
              <Button variant="secondary" onClick={pause}>
                <Pause className="h-4 w-4" aria-hidden="true" />
                Pause
              </Button>
              <Button variant="danger" onClick={stop}>
                <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                Stop
              </Button>
            </>
          )}
          {state === 'paused' && (
            <>
              <Button onClick={resume}>
                <Play className="h-4 w-4" aria-hidden="true" />
                Resume
              </Button>
              <Button variant="danger" onClick={stop}>
                <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                Stop
              </Button>
            </>
          )}
          {state === 'stopped' && (
            <Button variant="secondary" onClick={discard}>
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              Discard
            </Button>
          )}
          {(state === 'recording' || state === 'paused') && (
            <Button variant="ghost" onClick={discard}>
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              Discard &amp; re-record
            </Button>
          )}
          <Button variant="ghost" onClick={onSwitchToUpload}>
            Switch to Upload
          </Button>
        </div>
      </div>
    </div>
  );
}
