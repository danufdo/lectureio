import { useState } from 'react';
import { ChevronDown, SlidersHorizontal } from 'lucide-react';
import type { JobLanguage, JobSettings } from '../types';

interface GenerationSettingsProps {
  settings: JobSettings;
  onChange: (settings: JobSettings) => void;
  disabled?: boolean;
}

export function GenerationSettings({
  settings,
  onChange,
  disabled = false,
}: GenerationSettingsProps) {
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const update = <K extends keyof JobSettings>(key: K, value: JobSettings[K]) => {
    onChange({ ...settings, [key]: value });
  };

  return (
    <div className="space-y-5 rounded-2xl border border-slate-200/80 bg-slate-50/70 p-5">
      <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
        <SlidersHorizontal className="h-4 w-4 text-indigo-600" aria-hidden="true" />
        Generation settings
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="settings-cards" className="text-sm font-medium text-slate-800">
              Cards per chapter
            </label>
            <span className="rounded-md bg-white px-2 py-0.5 text-sm font-semibold text-indigo-700 ring-1 ring-inset ring-slate-200">
              {settings.cards_per_chapter}
            </span>
          </div>
          <input
            id="settings-cards"
            type="range"
            min={1}
            max={6}
            step={1}
            value={settings.cards_per_chapter}
            disabled={disabled}
            onChange={(event) => update('cards_per_chapter', Number(event.target.value))}
            className="mt-2 w-full accent-indigo-600"
          />
          <p className="mt-1 text-xs text-slate-500">Target number of grounded flashcards per chapter.</p>
        </div>

        <div>
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="settings-alpha" className="text-sm font-medium text-slate-800">
              Chapter sensitivity (alpha)
            </label>
            <span className="rounded-md bg-white px-2 py-0.5 text-sm font-semibold text-indigo-700 ring-1 ring-inset ring-slate-200">
              {settings.alpha.toFixed(2)}
            </span>
          </div>
          <input
            id="settings-alpha"
            type="range"
            min={0}
            max={1.5}
            step={0.05}
            value={settings.alpha}
            disabled={disabled}
            onChange={(event) => update('alpha', Number(event.target.value))}
            className="mt-2 w-full accent-indigo-600"
          />
          <p className="mt-1 text-xs text-slate-500">
            Higher values generally produce fewer, broader chapters.
          </p>
        </div>
      </div>

      <div className="sm:max-w-xs">
        <label htmlFor="settings-language" className="block text-sm font-medium text-slate-800">
          Language
        </label>
        <select
          id="settings-language"
          value={settings.language}
          disabled={disabled}
          onChange={(event) => update('language', event.target.value as JobLanguage)}
          className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          <option value="english">English — recommended</option>
          <option value="auto">Auto-detect English</option>
        </select>
      </div>

      <div className="border-t border-slate-200/80 pt-3">
        <button
          type="button"
          aria-expanded={advancedOpen}
          aria-controls="advanced-chaptering"
          onClick={() => setAdvancedOpen((open) => !open)}
          className="inline-flex items-center gap-1.5 rounded-lg text-sm font-medium text-slate-700 hover:text-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        >
          <ChevronDown
            className={`h-4 w-4 transition-transform motion-safe:transition-transform ${advancedOpen ? 'rotate-180' : ''}`}
            aria-hidden="true"
          />
          Advanced chaptering
        </button>

        {advancedOpen && (
          <div
            id="advanced-chaptering"
            className="mt-4 grid gap-4 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-3"
          >
            <div>
              <label htmlFor="settings-window" className="text-xs font-semibold text-slate-700">
                Window (3–20)
              </label>
              <input
                id="settings-window"
                type="range"
                min={3}
                max={20}
                step={1}
                value={settings.window}
                disabled={disabled}
                onChange={(event) => update('window', Number(event.target.value))}
                className="mt-2 w-full accent-indigo-600"
              />
              <span className="text-xs text-slate-500">{settings.window} sentences</span>
            </div>
            <div>
              <label
                htmlFor="settings-min-chapter-sentences"
                className="text-xs font-semibold text-slate-700"
              >
                Min chapter sentences (2–60)
              </label>
              <input
                id="settings-min-chapter-sentences"
                type="range"
                min={2}
                max={60}
                step={1}
                value={settings.min_chapter_sentences}
                disabled={disabled}
                onChange={(event) => update('min_chapter_sentences', Number(event.target.value))}
                className="mt-2 w-full accent-indigo-600"
              />
              <span className="text-xs text-slate-500">{settings.min_chapter_sentences} sentences</span>
            </div>
            <div>
              <label htmlFor="settings-min-depth" className="text-xs font-semibold text-slate-700">
                Min depth (0–1)
              </label>
              <input
                id="settings-min-depth"
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={settings.min_depth}
                disabled={disabled}
                onChange={(event) => update('min_depth', Number(event.target.value))}
                className="mt-2 w-full accent-indigo-600"
              />
              <span className="text-xs text-slate-500">{settings.min_depth.toFixed(2)}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
