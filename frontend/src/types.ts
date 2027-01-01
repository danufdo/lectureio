/** Types mirroring docs/API_CONTRACT.md (Wave 1). */

export type JobStatus =
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'cancelled'
  | 'interrupted';

export type JobStage =
  | 'queued'
  | 'normalizing'
  | 'transcribing'
  | 'chaptering'
  | 'summarizing'
  | 'generating_flashcards'
  | 'exporting'
  | 'complete';

export type JobKind = 'pipeline' | 'flashcards_only';

export type JobLanguage = 'english' | 'auto';

export type FilterProfile = 'standard' | 'relaxed';

export interface JobSettings {
  language: JobLanguage;
  alpha: number;
  cards_per_chapter: number;
  window: number;
  min_chapter_sentences: number;
  min_depth: number;
}

export interface RegenerateFlashcardsRequest {
  cards_per_chapter?: number;
  filter_profile?: FilterProfile;
}

export interface Sentence {
  text: string;
  start: number;
  end: number;
}

export interface Flashcard {
  id: string;
  chapter_id: number;
  question: string;
  answer: string;
  context: string;
  support: number;
  filter_profile: FilterProfile;
}

export interface CardDiagnostics {
  candidates: number;
  kept: number;
  rejected: Record<string, number>;
  filter_profile: FilterProfile;
  attempts: number;
}

export interface ChapterResult {
  id: number;
  start: number;
  end: number;
  text: string;
  summary: string;
  cards: Flashcard[];
  card_diagnostics: CardDiagnostics | null;
}

export interface JobModels {
  asr: string;
  embedder: string;
  summarizer: string;
  flashcards: string;
}

export interface JobResult {
  duration_sec: number;
  transcript: Sentence[];
  chapters: ChapterResult[];
  models: JobModels;
  timings: Record<string, number>;
  settings: JobSettings;
  total_cards: number;
}

export interface JobError {
  code: string | null;
  message: string;
  details: unknown;
}

export interface JobSource {
  filename: string;
  size_bytes: number | null;
  duration_sec: number | null;
}

export interface JobSummary {
  job_id: string;
  status: JobStatus;
  stage: JobStage;
  progress: number;
  message: string;
  queue_position: number | null;
  kind: JobKind;
  parent_job_id: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  finished_at: string | null;
  settings: JobSettings;
  source: JobSource;
  error: JobError | null;
}

export interface JobResponse extends JobSummary {
  result: JobResult | null;
}

export interface JobListResponse {
  jobs: JobSummary[];
}

export interface HealthResponse {
  status: string;
  version: string;
  mock_mode: boolean;
}

export interface ReadyResponse {
  ready: boolean;
  models_loaded: boolean;
  mock_mode: boolean;
  detail: string;
}

export type ExportKind = 'anki.csv' | 'result.json' | 'transcript.txt';

export const DEFAULT_SETTINGS: JobSettings = {
  language: 'english',
  alpha: 0.5,
  cards_per_chapter: 3,
  window: 6,
  min_chapter_sentences: 8,
  min_depth: 0.05,
};
