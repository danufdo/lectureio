import { FlaskConical } from 'lucide-react';

export function PreviewBanner({ mockMode }: { mockMode: boolean }) {
  if (!mockMode) return null;
  return (
    <div
      role="status"
      className="flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-amber-950"
    >
      <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
      <p className="text-sm leading-relaxed">
        <span className="font-semibold">Preview mode — simulated pipeline data</span>
        <span className="ml-1.5 text-amber-900/90">
          No models are running yet. Jobs use simulated stages and mock-identified output so you can
          explore the studio; results are not real model generations.
        </span>
      </p>
    </div>
  );
}
