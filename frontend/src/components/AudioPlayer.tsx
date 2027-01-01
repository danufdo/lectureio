import { useRef, useState, type RefObject } from 'react';
import { Headphones, Volume2 } from 'lucide-react';

interface AudioPlayerProps {
  src: string;
  audioRef?: RefObject<HTMLAudioElement | null>;
}

export function AudioPlayer({ src, audioRef }: AudioPlayerProps) {
  const fallbackRef = useRef<HTMLAudioElement | null>(null);
  const [error, setError] = useState(false);
  const ref = audioRef ?? fallbackRef;

  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white px-4 py-3 shadow-card sm:px-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="flex shrink-0 items-center gap-2 text-sm font-semibold text-slate-800">
          <Headphones className="h-4 w-4 text-indigo-600" aria-hidden="true" />
          Lecture audio
        </div>
        <audio
          ref={ref}
          controls
          preload="metadata"
          src={src}
          aria-label="Lecture audio player"
          onError={() => setError(true)}
          onLoadedMetadata={() => setError(false)}
          className="h-10 w-full flex-1"
        />
        <span className="hidden items-center gap-1 text-xs text-slate-400 sm:inline-flex">
          <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
          Click a timestamp to jump
        </span>
      </div>
      {error && (
        <p role="status" className="mt-2 text-xs text-amber-800">
          Audio preview could not be loaded right now. Chapters, transcript, and downloads are still
          available.
        </p>
      )}
    </div>
  );
}
