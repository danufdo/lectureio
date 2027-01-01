import { useMemo, useState } from 'react';
import { Check, Copy, FileText, Play, Search, X } from 'lucide-react';
import { copyToClipboard } from '../lib/clipboard';
import { formatTimestamp, formatTimestampedTranscript } from '../lib/format';
import type { Sentence } from '../types';
import { Button, Card } from './ui';

interface TranscriptTabProps {
  sentences: Sentence[];
  onSeek: (seconds: number) => void;
}

export function TranscriptTab({ sentences, onSeek }: TranscriptTabProps) {
  const [query, setQuery] = useState('');
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle');

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return sentences;
    return sentences.filter((sentence) => (sentence.text ?? '').toLowerCase().includes(needle));
  }, [sentences, query]);

  const handleCopy = async () => {
    const ok = await copyToClipboard(formatTimestampedTranscript(sentences));
    setCopyState(ok ? 'copied' : 'failed');
    window.setTimeout(() => setCopyState('idle'), 2500);
  };

  if (sentences.length === 0) {
    return (
      <Card className="p-8 text-center">
        <FileText className="mx-auto h-8 w-8 text-slate-300" aria-hidden="true" />
        <h3 className="mt-3 text-base font-semibold text-slate-900">No transcript available</h3>
        <p className="mt-1 text-sm text-slate-500">
          This job did not produce a searchable transcript.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-3 p-4">
        <div className="relative min-w-[200px] flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <label htmlFor="transcript-search" className="sr-only">
            Search transcript
          </label>
          <input
            id="transcript-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search transcript…"
            className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-9 text-sm text-slate-900 placeholder:text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery('')}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>
        <span className="text-xs text-slate-500" aria-live="polite">
          Showing {filtered.length} of {sentences.length} sentences
        </span>
        <Button variant="secondary" onClick={handleCopy}>
          {copyState === 'copied' ? (
            <>
              <Check className="h-4 w-4 text-teal-600" aria-hidden="true" />
              Copied
            </>
          ) : (
            <>
              <Copy className="h-4 w-4" aria-hidden="true" />
              Copy all
            </>
          )}
        </Button>
        {copyState === 'failed' && (
          <span role="status" className="text-xs text-rose-700">
            Could not copy to clipboard.
          </span>
        )}
      </Card>

      {filtered.length === 0 ? (
        <Card className="p-8 text-center text-sm text-slate-600">
          No sentences match “{query}”. Try a different phrase.
        </Card>
      ) : (
        <Card className="divide-y divide-slate-100 px-4 py-1 sm:px-6">
          {filtered.map((sentence, index) => (
            <div key={`${sentence.start}-${index}`} className="flex items-start gap-3 py-3">
              <button
                type="button"
                onClick={() => onSeek(sentence.start ?? 0)}
                aria-label={`Play at ${formatTimestamp(sentence.start)}`}
                className="mt-0.5 inline-flex shrink-0 items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600 hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <Play className="h-2.5 w-2.5 fill-current" aria-hidden="true" />
                {formatTimestamp(sentence.start)}
              </button>
              <p className="text-sm leading-7 text-slate-700">{sentence.text}</p>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
