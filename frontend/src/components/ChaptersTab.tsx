import { useState } from 'react';
import { ChevronDown, FileText, Layers, Play } from 'lucide-react';
import { formatDuration, formatTimestamp } from '../lib/format';
import type { ChapterResult } from '../types';
import { Badge, Card } from './ui';

interface ChaptersTabProps {
  chapters: ChapterResult[];
  onSeek: (seconds: number) => void;
}

export function ChaptersTab({ chapters, onSeek }: ChaptersTabProps) {
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});

  if (!chapters.length) {
    return (
      <Card className="p-8 text-center">
        <Layers className="mx-auto h-8 w-8 text-slate-300" aria-hidden="true" />
        <h3 className="mt-3 text-base font-semibold text-slate-900">No chapters detected</h3>
        <p className="mt-1 text-sm text-slate-500">
          The transcript may be too short for chapter segmentation. Try adjusting chapter sensitivity
          in a new session.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-3">
      {chapters.map((chapter, index) => {
        const isOpen = Boolean(expanded[chapter.id]);
        const cardCount = Array.isArray(chapter.cards) ? chapter.cards.length : 0;
        return (
          <Card key={chapter.id ?? index} className="overflow-hidden">
            <div className="p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-50 text-xs font-bold text-indigo-700 ring-1 ring-inset ring-indigo-100">
                    {chapter.id ?? index + 1}
                  </span>
                  <button
                    type="button"
                    onClick={() => onSeek(chapter.start ?? 0)}
                    aria-label={`Play chapter ${chapter.id ?? index + 1} at ${formatTimestamp(chapter.start)}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1 font-mono text-xs font-medium text-slate-700 transition-colors hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                  >
                    <Play className="h-3 w-3 fill-current" aria-hidden="true" />
                    [{formatTimestamp(chapter.start)} – {formatTimestamp(chapter.end)}]
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone="teal">
                    {cardCount} {cardCount === 1 ? 'card' : 'cards'}
                  </Badge>
                  <Badge tone="slate">{formatDuration(chapter.end - chapter.start)}</Badge>
                </div>
              </div>

              <h3 className="mt-4 text-sm font-medium leading-relaxed text-slate-800">
                {chapter.summary || 'No summary available for this chapter.'}
              </h3>

              <button
                type="button"
                aria-expanded={isOpen}
                onClick={() =>
                  setExpanded((prev) => ({ ...prev, [chapter.id]: !prev[chapter.id] }))
                }
                className="mt-4 inline-flex items-center gap-1.5 rounded-lg text-xs font-semibold text-indigo-700 hover:text-indigo-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform motion-safe:transition-transform ${isOpen ? 'rotate-180' : ''}`}
                  aria-hidden="true"
                />
                {isOpen ? 'Hide transcript' : 'Show transcript'}
              </button>
            </div>

            {isOpen && (
              <div className="border-t border-slate-100 bg-slate-50/70 px-5 py-4 sm:px-6">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  Chapter transcript
                </div>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
                  {chapter.text || 'No transcript text is available for this chapter.'}
                </p>
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}
