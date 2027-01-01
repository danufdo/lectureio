import {
  DEFAULT_SETTINGS,
  type CardDiagnostics,
  type ChapterResult,
  type Flashcard,
  type JobResponse,
  type JobResult,
  type JobSettings,
} from '../types';

export const HEALTH_OK = { status: 'ok', version: '0.1.0', mock_mode: false };
export const HEALTH_MOCK = { status: 'ok', version: '0.1.0', mock_mode: true };

export const SAMPLE_SETTINGS: JobSettings = { ...DEFAULT_SETTINGS };

export const SAMPLE_CARDS: Flashcard[] = [
  {
    id: '1-1',
    chapter_id: 1,
    question: 'What is linear independence?',
    answer: 'No vector in the set can be written as a combination of the others.',
    context: 'A set of vectors is linearly independent when none is a linear combination of the rest.',
    support: 0.91,
    filter_profile: 'standard',
  },
  {
    id: '1-2',
    chapter_id: 1,
    question: 'How is a basis defined?',
    answer: 'A linearly independent spanning set for the vector space.',
    context: 'A basis is a linearly independent set that spans the whole space.',
    support: 0.84,
    filter_profile: 'relaxed',
  },
  {
    id: '2-1',
    chapter_id: 2,
    question: 'What does the rank of a matrix measure?',
    answer: 'The dimension of its column space.',
    context: 'Rank equals the number of linearly independent columns of the matrix.',
    support: 0.95,
    filter_profile: 'standard',
  },
];

export const SAMPLE_DIAGNOSTICS: CardDiagnostics = {
  candidates: 12,
  kept: 3,
  rejected: { low_support: 4, duplicate: 5 },
  filter_profile: 'standard',
  attempts: 1,
};

export const SAMPLE_CHAPTERS: ChapterResult[] = [
  {
    id: 1,
    start: 0,
    end: 92.4,
    text: 'Today we discuss vector spaces and linear independence in detail.',
    summary: 'Introduction to vector spaces and linear independence.',
    cards: SAMPLE_CARDS.slice(0, 2),
    card_diagnostics: SAMPLE_DIAGNOSTICS,
  },
  {
    id: 2,
    start: 92.4,
    end: 180,
    text: 'The rank of a matrix tells us about the dimension of its column space.',
    summary: 'Matrix rank and column space.',
    cards: SAMPLE_CARDS.slice(2),
    card_diagnostics: null,
  },
];

export const SAMPLE_RESULT: JobResult = {
  duration_sec: 180,
  transcript: [
    { text: 'Today we discuss vector spaces.', start: 0, end: 4.2 },
    { text: 'Linear independence means no redundant vectors.', start: 4.2, end: 9.5 },
    { text: 'The rank of a matrix is its column space dimension.', start: 92.4, end: 98.1 },
  ],
  chapters: SAMPLE_CHAPTERS,
  models: {
    asr: 'openai/whisper-small',
    embedder: 'sentence-transformers/all-MiniLM-L6-v2',
    summarizer: 'sshleifer/distilbart-cnn-12-6',
    flashcards: 'google/flan-t5-base',
  },
  timings: { normalize: 1.2, transcribe: 4.5, summarize: 2.1, flashcards: 3.2 },
  settings: { ...SAMPLE_SETTINGS },
  total_cards: SAMPLE_CARDS.length,
};

export function makeJob(overrides: Partial<JobResponse> = {}): JobResponse {
  return {
    job_id: 'job-1',
    status: 'queued',
    stage: 'queued',
    progress: 0,
    message: 'Queued',
    queue_position: 0,
    kind: 'pipeline',
    parent_job_id: null,
    created_at: '2026-12-30T00:00:00Z',
    updated_at: '2026-12-30T00:00:00Z',
    started_at: null,
    finished_at: null,
    settings: { ...SAMPLE_SETTINGS },
    source: { filename: 'lecture.mp3', size_bytes: 123456, duration_sec: 180 },
    error: null,
    result: null,
    ...overrides,
  };
}

export function makeSucceededJob(overrides: Partial<JobResponse> = {}): JobResponse {
  return makeJob({
    status: 'succeeded',
    stage: 'complete',
    progress: 1,
    message: 'Complete',
    started_at: '2026-12-30T00:00:01Z',
    finished_at: '2026-12-30T00:00:15Z',
    result: SAMPLE_RESULT,
    ...overrides,
  });
}

export function makeMockResultJob(overrides: Partial<JobResponse> = {}): JobResponse {
  return makeSucceededJob({
    job_id: 'mock-job',
    ...overrides,
    result: {
      ...SAMPLE_RESULT,
      models: {
        asr: 'mock/whisper-small',
        embedder: 'mock/minilm',
        summarizer: 'mock/distilbart',
        flashcards: 'mock/flan-t5-base',
      },
      ...(overrides.result ?? {}),
    },
  });
}
