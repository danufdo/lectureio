import { useEffect, useState } from 'react';

interface FilePreview {
  objectUrl: string | null;
  duration: number | null;
}

/** Creates an object URL with cleanup and best-effort metadata duration. */
export function useFilePreview(file: File | null): FilePreview {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number | null>(null);

  useEffect(() => {
    if (!file) {
      setObjectUrl(null);
      setDuration(null);
      return;
    }
    if (typeof URL.createObjectURL !== 'function') {
      setObjectUrl(null);
      setDuration(null);
      return;
    }

    const url = URL.createObjectURL(file);
    setObjectUrl(url);
    setDuration(null);

    let cancelled = false;
    const audio = new Audio();
    audio.preload = 'metadata';
    const cleanupAudio = () => {
      audio.removeAttribute('src');
      audio.load();
    };
    const onLoaded = () => {
      if (cancelled) return;
      setDuration(Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : null);
      cleanupAudio();
    };
    const onError = () => {
      if (cancelled) return;
      setDuration(null);
      cleanupAudio();
    };
    audio.addEventListener('loadedmetadata', onLoaded);
    audio.addEventListener('error', onError);
    audio.src = url;

    return () => {
      cancelled = true;
      audio.removeEventListener('loadedmetadata', onLoaded);
      audio.removeEventListener('error', onError);
      cleanupAudio();
      URL.revokeObjectURL(url);
    };
  }, [file]);

  return { objectUrl, duration };
}
