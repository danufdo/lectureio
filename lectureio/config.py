from dataclasses import dataclass


@dataclass
class Config:
    # Models
    asr_model: str = "openai/whisper-small"
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    summarizer_model: str = "sshleifer/distilbart-cnn-12-6"
    flashcard_model: str = "google/flan-t5-base"

    # ASR
    language: str | None = None  # e.g. "english", "sinhala", "tamil"; None = auto-detect
    chunk_length_s: int = 30
    stride_length_s: int = 5
    max_audio_minutes: float = 30.0  # guard for free CPU Spaces

    # Chaptering (TextTiling-style on sentence embeddings)
    window: int = 6  # sentences on each side of a gap
    alpha: float = 0.5  # boundary threshold = mean(depth) + alpha * std(depth)
    min_chapter_sentences: int = 8
    min_depth: float = 0.05  # absolute depth floor; stops spurious chapters in homogeneous text
    smooth_k: int = 1  # moving-average half-width over gap similarities
    num_chapters: int | None = None  # force an exact chapter count (1 -> no boundaries); overrides alpha

    # Summarisation
    summary_max_input_tokens: int = 800
    summary_max_len: int = 120
    summary_min_len: int = 30
    min_words_to_summarize: int = 60

    # Flashcards
    cards_per_chapter: int = 3
    candidate_multiplier: int = 2  # generate N * cards_per_chapter, keep the best N
    dedup_threshold: float = 0.85
    min_answer_support: float = 0.5  # fraction of answer content words found in the source context
    min_question_words: int = 5
    max_question_words: int = 30
    min_answer_words: int = 1
    max_answer_words: int = 60
