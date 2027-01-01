import { useEffect, useRef, useState } from 'react';
import { RefreshCw, X } from 'lucide-react';
import type { FilterProfile, RegenerateFlashcardsRequest } from '../types';
import { Button, Spinner } from './ui';

interface RegeneratePanelProps {
  initialCardsPerChapter: number;
  initialProfile?: FilterProfile;
  submitting: boolean;
  error: string | null;
  onSubmit: (request: RegenerateFlashcardsRequest) => void;
  onClose: () => void;
}

export function RegeneratePanel({
  initialCardsPerChapter,
  initialProfile = 'standard',
  submitting,
  error,
  onSubmit,
  onClose,
}: RegeneratePanelProps) {
  const [cardsPerChapter, setCardsPerChapter] = useState(
    Math.min(6, Math.max(1, initialCardsPerChapter)),
  );
  const [profile, setProfile] = useState<FilterProfile>(initialProfile);
  const selectRef = useRef<HTMLSelectElement | null>(null);

  useEffect(() => {
    selectRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  return (
    <div
      role="region"
      aria-label="Regenerate flashcards"
      className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-5"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Regenerate flashcards</h3>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Creates a new job using the saved transcript and chapters — no re-transcription. Your
            current results stay unchanged.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close regenerate panel"
          className="rounded-lg p-1 text-slate-500 hover:bg-white hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="regen-cards" className="block text-xs font-semibold text-slate-700">
            Cards per chapter
          </label>
          <input
            id="regen-cards"
            type="range"
            min={1}
            max={6}
            step={1}
            value={cardsPerChapter}
            disabled={submitting}
            onChange={(event) => setCardsPerChapter(Number(event.target.value))}
            className="mt-2 w-full accent-indigo-600"
          />
          <span className="text-xs text-slate-600">{cardsPerChapter} cards</span>
        </div>
        <div>
          <label htmlFor="regen-profile" className="block text-xs font-semibold text-slate-700">
            Filter profile
          </label>
          <select
            ref={selectRef}
            id="regen-profile"
            value={profile}
            disabled={submitting}
            onChange={(event) => setProfile(event.target.value as FilterProfile)}
            className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <option value="standard">Standard</option>
            <option value="relaxed">Relaxed</option>
          </select>
        </div>
      </div>

      <p className="mt-3 text-xs leading-relaxed text-slate-600">
        <strong className="font-semibold text-slate-800">Standard</strong> uses normal filtering with
        a bounded retry. <strong className="font-semibold text-slate-800">Relaxed</strong> starts with
        wider format and length windows while keeping grounding checks active.
      </p>

      {error && (
        <p
          role="alert"
          className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
        >
          {error}
        </p>
      )}

      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" type="button" onClick={onClose} disabled={submitting}>
          Cancel
        </Button>
        <Button
          type="button"
          disabled={submitting}
          onClick={() => onSubmit({ cards_per_chapter: cardsPerChapter, filter_profile: profile })}
        >
          {submitting ? <Spinner /> : <RefreshCw className="h-4 w-4" aria-hidden="true" />}
          {submitting ? 'Starting…' : 'Regenerate cards'}
        </Button>
      </div>
    </div>
  );
}
