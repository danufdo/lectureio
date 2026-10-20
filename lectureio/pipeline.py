import time
from dataclasses import asdict

from . import asr as asr_mod
from . import chaptering, flashcards, summarize
from .config import Config
from .utils import audio_duration


class LectureIO:
    """Chains ASR -> chaptering -> summaries -> flashcards. Models load lazily and are reused."""

    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or Config()
        self._asr = None
        self._embedder = None
        self._summarizer = None
        self._flash = None

    # -- lazy model getters --------------------------------------------------
    @property
    def asr(self):
        if self._asr is None:
            self._asr = asr_mod.load_asr(self.cfg)
        return self._asr

    @property
    def embedder(self):
        if self._embedder is None:
            self._embedder = chaptering.load_embedder(self.cfg.embed_model)
        return self._embedder

    @property
    def summarizer(self):
        if self._summarizer is None:
            self._summarizer = summarize.load_summarizer(self.cfg)
        return self._summarizer

    @property
    def flash(self):
        if self._flash is None:
            self._flash = flashcards.load_flashcard_model(self.cfg)
        return self._flash

    # -- stages ----------------------------------------------------------------
    def transcribe(self, audio_path: str) -> dict:
        chunks = asr_mod.transcribe(self.asr, audio_path, self.cfg)
        return {
            "audio": str(audio_path),
            "duration_sec": audio_duration(audio_path),
            "chunks": chunks,
            "sentences": asr_mod.chunks_to_sentences(chunks),
        }

    def chapter(self, sentences: list[dict]):
        texts = [s["text"] for s in sentences]
        emb = chaptering.embed_texts(self.embedder, texts)
        boundaries = chaptering.segment_embeddings(
            emb,
            window=self.cfg.window,
            alpha=self.cfg.alpha,
            min_chapter_sentences=self.cfg.min_chapter_sentences,
            smooth_k=self.cfg.smooth_k,
            num_chapters=self.cfg.num_chapters,
            min_depth=self.cfg.min_depth,
        )
        return chaptering.build_chapters(sentences, boundaries), emb

    def enrich(self, chapters: list[dict], sentences: list[dict], emb, progress=None) -> list[dict]:
        embed_fn = lambda texts: chaptering.embed_texts(self.embedder, texts)  # noqa: E731
        for i, ch in enumerate(chapters):
            if progress:
                progress((i + 1) / max(len(chapters), 1), f"Chapter {i + 1}/{len(chapters)}")
            a, b = ch["first_sentence"], ch["last_sentence"] + 1
            ch["summary"] = summarize.summarize_text(self.summarizer, ch["text"], self.cfg)
            ch["cards"] = flashcards.generate_cards(
                self.flash, [s["text"] for s in sentences[a:b]], emb[a:b], self.cfg, embed_fn
            )
        return chapters

    # -- full run --------------------------------------------------------------
    def process(self, audio_path: str, progress=None) -> dict:
        timings: dict[str, float] = {}
        dur = audio_duration(audio_path)
        if dur is not None and dur > self.cfg.max_audio_minutes * 60:
            raise ValueError(
                f"Audio is {dur / 60:.1f} min; the limit is {self.cfg.max_audio_minutes:.0f} min."
            )

        t = time.time()
        if progress:
            progress(0.05, "Transcribing")
        tr = self.transcribe(audio_path)
        timings["asr_s"] = time.time() - t
        if not tr["sentences"]:
            raise ValueError("No speech was detected in this recording.")

        t = time.time()
        if progress:
            progress(0.5, "Finding chapters")
        chapters, emb = self.chapter(tr["sentences"])
        timings["chaptering_s"] = time.time() - t

        t = time.time()
        chapters = self.enrich(chapters, tr["sentences"], emb, progress)
        timings["summaries_and_cards_s"] = time.time() - t

        return {**tr, "chapters": chapters, "config": asdict(self.cfg), "timings": timings}

    def process_cached(self, transcript: dict) -> dict:
        """Skip ASR: reuse a transcript JSON produced earlier (fast iteration on later stages)."""
        chapters, emb = self.chapter(transcript["sentences"])
        chapters = self.enrich(chapters, transcript["sentences"], emb)
        return {**transcript, "chapters": chapters, "config": asdict(self.cfg)}
