import { useRef, useState } from 'react';
import {
  AudioLines,
  BookMarked,
  FileAudio,
  LockKeyhole,
  Mic,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { ACCEPTED_EXTENSIONS } from '../lib/api';
import { formatBytes, formatDuration, validateUploadFile } from '../lib/format';
import { useFilePreview } from '../hooks/useFilePreview';
import type { JobSettings } from '../types';
import { GenerationSettings } from './GenerationSettings';
import { RecordingPanel } from './RecordingPanel';
import { Badge, Button, Card, IconButton, Spinner } from './ui';

type InputTab = 'upload' | 'record';

interface InputPanelProps {
  file: File | null;
  onFileChange: (file: File | null) => void;
  settings: JobSettings;
  onSettingsChange: (settings: JobSettings) => void;
  onSubmit: () => void;
  submitting: boolean;
  submitError: string | null;
  recordingActive: boolean;
  onRecordingActiveChange: (active: boolean) => void;
  notice: string | null;
}

export function InputPanel({
  file,
  onFileChange,
  settings,
  onSettingsChange,
  onSubmit,
  submitting,
  submitError,
  recordingActive,
  onRecordingActiveChange,
  notice,
}: InputPanelProps) {
  const [tab, setTab] = useState<InputTab>('upload');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const { objectUrl, duration } = useFilePreview(file);

  const acceptFile = (candidate: File | undefined | null) => {
    if (!candidate) return;
    const validationError = validateUploadFile(candidate);
    if (validationError) {
      setUploadError(validationError);
      onFileChange(null);
      return;
    }
    setUploadError(null);
    onFileChange(candidate);
  };

  return (
    <div className="space-y-6">
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-6 pb-5 pt-6 sm:px-8">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="indigo">
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              Lecture study studio
            </Badge>
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
              <LockKeyhole className="h-3.5 w-3.5" aria-hidden="true" />
              Local-first processing
            </span>
          </div>
          <h1 className="mt-3 text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
            Turn a recording into study material
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-600">
            Upload or record a lecture to get structured chapters, a searchable transcript, and
            grounded flashcards you can export to Anki.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Badge tone="slate">
              <AudioLines className="h-3 w-3 text-indigo-500" aria-hidden="true" />
              Whisper transcription
            </Badge>
            <Badge tone="slate">
              <BookMarked className="h-3 w-3 text-teal-600" aria-hidden="true" />
              Chapter summaries
            </Badge>
            <Badge tone="slate">
              <Sparkles className="h-3 w-3 text-indigo-500" aria-hidden="true" />
              Model flashcards
            </Badge>
          </div>
        </div>

        <div className="px-6 py-5 sm:px-8">
          <div
            role="tablist"
            aria-label="Input method"
            className="inline-flex rounded-xl bg-slate-100 p-1"
          >
            <button
              type="button"
              role="tab"
              id="tab-upload"
              aria-selected={tab === 'upload'}
              aria-controls="panel-upload"
              onClick={() => setTab('upload')}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                tab === 'upload'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <UploadCloud className="h-4 w-4" aria-hidden="true" />
              Upload audio/video
            </button>
            <button
              type="button"
              role="tab"
              id="tab-record"
              aria-selected={tab === 'record'}
              aria-controls="panel-record"
              onClick={() => setTab('record')}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                tab === 'record'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Mic className="h-4 w-4" aria-hidden="true" />
              Record microphone
            </button>
          </div>

          <div className="mt-5">
            {tab === 'upload' ? (
              <div role="tabpanel" id="panel-upload" aria-labelledby="tab-upload">
                {notice && (
                  <div
                    role="status"
                    className="mb-3 rounded-xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-sm text-teal-900"
                  >
                    {notice}
                  </div>
                )}
                <div
                  onDragOver={(event) => {
                    event.preventDefault();
                    setDragActive(true);
                  }}
                  onDragLeave={() => setDragActive(false)}
                  onDrop={(event) => {
                    event.preventDefault();
                    setDragActive(false);
                    acceptFile(event.dataTransfer.files?.[0]);
                  }}
                  className={`flex flex-col items-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
                    dragActive
                      ? 'border-indigo-400 bg-indigo-50/60'
                      : 'border-slate-200 bg-slate-50/50'
                  }`}
                >
                  <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-indigo-600 shadow-sm ring-1 ring-inset ring-slate-200">
                    <UploadCloud className="h-6 w-6" aria-hidden="true" />
                  </div>
                  <p className="mt-3 text-sm font-semibold text-slate-900">
                    Drag and drop your lecture here
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    {ACCEPTED_EXTENSIONS.join(', ')} · up to 200 MB · 20 minutes max
                  </p>
                  <input
                    ref={inputRef}
                    type="file"
                    accept={ACCEPTED_EXTENSIONS.join(',')}
                    aria-label="Choose audio or video file"
                    className="sr-only"
                    onChange={(event) => {
                      acceptFile(event.target.files?.[0]);
                      event.target.value = '';
                    }}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    className="mt-4"
                    onClick={() => inputRef.current?.click()}
                  >
                    Choose file
                  </Button>
                </div>

                {uploadError && (
                  <p
                    role="alert"
                    className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-800"
                  >
                    {uploadError}
                  </p>
                )}

                {file && (
                  <div className="mt-4 flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                        <FileAudio className="h-5 w-5" aria-hidden="true" />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900" title={file.name}>
                          {file.name}
                        </p>
                        <p className="text-xs text-slate-500">
                          {formatBytes(file.size)}
                          {duration !== null ? ` · ${formatDuration(duration)}` : ''}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      {objectUrl && (
                        <audio
                          controls
                          src={objectUrl}
                          aria-label={`Preview ${file.name}`}
                          className="h-9 w-48 max-w-full sm:w-56"
                        />
                      )}
                      <IconButton label="Remove file" onClick={() => onFileChange(null)}>
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </IconButton>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div role="tabpanel" id="panel-record" aria-labelledby="tab-record">
                <RecordingPanel
                  onRecorded={(recordedFile) => {
                    setUploadError(null);
                    onFileChange(recordedFile);
                    setTab('upload');
                  }}
                  onSwitchToUpload={() => setTab('upload')}
                  onActiveChange={onRecordingActiveChange}
                />
              </div>
            )}
          </div>
        </div>
      </Card>

      <Card className="p-6 sm:p-8">
        <GenerationSettings settings={settings} onChange={onSettingsChange} disabled={submitting} />

        {submitError && (
          <div
            role="alert"
            className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            {submitError}
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-500">
            Audio is normalized before transcription. Processing starts as soon as you submit.
          </p>
          <Button
            type="button"
            onClick={onSubmit}
            disabled={!file || submitting || recordingActive}
            className="min-w-[190px]"
          >
            {submitting ? (
              <>
                <Spinner />
                Submitting…
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                Generate study pack
              </>
            )}
          </Button>
        </div>
      </Card>
    </div>
  );
}
