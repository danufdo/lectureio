import { useState } from 'react';
import {
  Eye,
  EyeOff,
  LayoutGrid,
  List,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { formatTimestamp } from '../lib/format';
import { aggregateDiagnostics, describeRejectionReason, flattenCards } from '../lib/jobHelpers';
import type {
  ChapterResult,
  JobSettings,
  RegenerateFlashcardsRequest,
} from '../types';
import { RegeneratePanel } from './RegeneratePanel';
import { Badge, Button, Card, IconButton } from './ui';

interface FlashcardsTabProps {
  chapters: ChapterResult[];
  settings: JobSettings;
  onSeek: (seconds: number) => void;
  onRegenerate: (request: RegenerateFlashcardsRequest) => void;
  regenerating: boolean;
  regenerateError: string | null;
  regenerateOpen?: boolean;
  onRegenerateOpenChange?: (open: boolean) => void;
}

export function FlashcardsTab({
  chapters,
  settings,
  onSeek,
  onRegenerate,
  regenerating,
  regenerateError,
  regenerateOpen: controlledOpen,
  onRegenerateOpenChange,
}: FlashcardsTabProps) {
  const [internalOpen, setInternalOpen] = useState(false);
  const regenOpen = controlledOpen ?? internalOpen;
  const setRegenOpen = (open: boolean) => {
    if (onRegenerateOpenChange) onRegenerateOpenChange(open);
    else setInternalOpen(open);
  };

  const [chapterFilter, setChapterFilter] = useState<string>('all');
  const [layout, setLayout] = useState<'grid' | 'stack'>('grid');
  const [revealAll, setRevealAll] = useState(false);
  const [revealedIds, setRevealedIds] = useState<Record<string, boolean>>({});
  const [contextOpen, setContextOpen] = useState<Record<string, boolean>>({});

  const cards = flattenCards({ chapters });
  const filteredCards =
    chapterFilter === 'all'
      ? cards
      : cards.filter((card) => String(card.chapterNumber) === chapterFilter);
  const diagnostics = aggregateDiagnostics(chapters);

  if (cards.length === 0) {
    return (
      <div className="space-y-4">
        <Card className="p-8">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-50 text-amber-700">
            <Sparkles className="h-6 w-6" aria-hidden="true" />
          </div>
          <h3 className="mt-4 text-center text-lg font-semibold text-slate-900">
            No flashcards passed the quality filters
          </h3>
          <p className="mx-auto mt-2 max-w-xl text-center text-sm leading-relaxed text-slate-600">
            No candidates met the grounding and format requirements for this lecture. No cards are
            invented when the source does not support them — you can regenerate with a higher target
            or the relaxed profile, which widens format windows while keeping grounding checks.
          </p>

          {diagnostics && (
            <div className="mx-auto mt-6 max-w-xl rounded-2xl border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <ShieldCheck className="h-4 w-4 text-indigo-600" aria-hidden="true" />
                Filtering diagnostics
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl bg-white p-2.5 ring-1 ring-inset ring-slate-200">
                  <div className="text-lg font-semibold text-slate-900">{diagnostics.candidates}</div>
                  <div className="text-[11px] text-slate-500">Candidates</div>
                </div>
                <div className="rounded-xl bg-white p-2.5 ring-1 ring-inset ring-slate-200">
                  <div className="text-lg font-semibold text-teal-700">{diagnostics.kept}</div>
                  <div className="text-[11px] text-slate-500">Kept</div>
                </div>
                <div className="rounded-xl bg-white p-2.5 ring-1 ring-inset ring-slate-200">
                  <div className="text-lg font-semibold text-slate-900">{diagnostics.attempts}</div>
                  <div className="text-[11px] text-slate-500">Attempts</div>
                </div>
              </div>
              {Object.keys(diagnostics.rejected).length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {Object.entries(diagnostics.rejected).map(([reason, count]) => (
                    <Badge key={reason} tone="rose">
                      {describeRejectionReason(reason)}: {count}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="mt-6 flex justify-center">
            <Button
              onClick={() => {
                setRegenOpen(true);
              }}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Regenerate with relaxed filters
            </Button>
          </div>
        </Card>

        {regenOpen && (
          <RegeneratePanel
            initialCardsPerChapter={Math.min(6, settings.cards_per_chapter + 1)}
            initialProfile="relaxed"
            submitting={regenerating}
            error={regenerateError}
            onSubmit={onRegenerate}
            onClose={() => setRegenOpen(false)}
          />
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-3 p-4">
        <div className="min-w-[160px] flex-1">
          <label htmlFor="chapter-filter" className="sr-only">
            Filter by chapter
          </label>
          <select
            id="chapter-filter"
            value={chapterFilter}
            onChange={(event) => setChapterFilter(event.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <option value="all">All chapters ({cards.length})</option>
            {chapters.map((chapter, index) => {
              const count = Array.isArray(chapter.cards) ? chapter.cards.length : 0;
              return (
                <option key={chapter.id ?? index} value={String(chapter.id)}>
                  Chapter {chapter.id ?? index + 1} ({count})
                </option>
              );
            })}
          </select>
        </div>

        <div className="inline-flex rounded-xl bg-slate-100 p-1" role="group" aria-label="Card layout">
          <IconButton
            label="Grid view"
            aria-pressed={layout === 'grid'}
            onClick={() => setLayout('grid')}
            className={layout === 'grid' ? 'bg-white text-indigo-700 shadow-sm' : ''}
          >
            <LayoutGrid className="h-4 w-4" aria-hidden="true" />
          </IconButton>
          <IconButton
            label="Stack view"
            aria-pressed={layout === 'stack'}
            onClick={() => setLayout('stack')}
            className={layout === 'stack' ? 'bg-white text-indigo-700 shadow-sm' : ''}
          >
            <List className="h-4 w-4" aria-hidden="true" />
          </IconButton>
        </div>

        <Button variant="secondary" onClick={() => setRevealAll((value) => !value)}>
          {revealAll ? (
            <>
              <EyeOff className="h-4 w-4" aria-hidden="true" />
              Hide answers
            </>
          ) : (
            <>
              <Eye className="h-4 w-4" aria-hidden="true" />
              Reveal all answers
            </>
          )}
        </Button>

        <Button variant="secondary" onClick={() => setRegenOpen(!regenOpen)}>
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Regenerate
        </Button>
      </Card>

      {regenOpen && (
        <RegeneratePanel
          initialCardsPerChapter={settings.cards_per_chapter}
          submitting={regenerating}
          error={regenerateError}
          onSubmit={(request) => {
            onRegenerate(request);
          }}
          onClose={() => setRegenOpen(false)}
        />
      )}

      {filteredCards.length === 0 ? (
        <Card className="p-8 text-center text-sm text-slate-600">
          No cards for this chapter.
        </Card>
      ) : (
        <div className={layout === 'grid' ? 'grid gap-3 md:grid-cols-2' : 'space-y-3'}>
          {filteredCards.map((card) => {
            const key = card.id || `${card.chapterNumber}-${card.flatIndex}`;
            const showAnswer = revealAll || Boolean(revealedIds[key]);
            const showContext = Boolean(contextOpen[key]);
            const support = Number.isFinite(card.support) ? card.support : null;
            return (
              <Card key={key} className="flex flex-col p-5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone="indigo">Chapter {card.chapterNumber}</Badge>
                  <Badge tone={card.filter_profile === 'relaxed' ? 'amber' : 'slate'}>
                    {card.filter_profile === 'relaxed' ? 'Relaxed filter' : 'Standard filter'}
                  </Badge>
                  {support !== null && (
                    <Badge tone={support >= 0.7 ? 'teal' : 'slate'}>
                      Support {support.toFixed(2)}
                    </Badge>
                  )}
                  <button
                    type="button"
                    onClick={() => onSeek(card.chapterStart ?? 0)}
                    aria-label={`Jump to chapter ${card.chapterNumber} at ${formatTimestamp(card.chapterStart)}`}
                    className="ml-auto rounded-md px-1.5 py-0.5 font-mono text-[11px] text-slate-500 hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                  >
                    {formatTimestamp(card.chapterStart)}
                  </button>
                </div>

                <h3 className="mt-3 text-sm font-semibold leading-relaxed text-slate-900">
                  {card.question}
                </h3>

                <button
                  type="button"
                  aria-expanded={showAnswer}
                  onClick={() =>
                    setRevealedIds((prev) => ({ ...prev, [key]: !prev[key] }))
                  }
                  className="mt-3 inline-flex w-fit items-center gap-1.5 rounded-lg text-xs font-semibold text-indigo-700 hover:text-indigo-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                >
                  <Play className="h-3 w-3" aria-hidden="true" />
                  {showAnswer ? 'Hide answer' : 'Reveal answer'}
                </button>

                {showAnswer && (
                  <div className="mt-3 rounded-xl border border-teal-200/80 bg-teal-50/60 px-3.5 py-3 text-sm leading-relaxed text-slate-800">
                    {card.answer}
                  </div>
                )}

                {card.context && (
                  <div className="mt-4 border-t border-slate-100 pt-3">
                    <button
                      type="button"
                      aria-expanded={showContext}
                      onClick={() =>
                        setContextOpen((prev) => ({ ...prev, [key]: !prev[key] }))
                      }
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      {showContext ? 'Hide source context' : 'Source context'}
                    </button>
                    {showContext && (
                      <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs leading-relaxed text-slate-600">
                        {card.context}
                      </p>
                    )}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
