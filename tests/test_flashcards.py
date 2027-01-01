import numpy as np

from lectureio.config import Config
from lectureio.flashcards import (
    Q_PROMPT, answer_support, content_tokens, filter_cards, filter_cards_with_stats,
    generate_cards, generate_cards_with_stats, pick_context_windows,
)
from test_fakes import FakeEmbedder, FakeFlashModel, make_qa_for_sentences, make_sentences

CTX = "Mitochondria produce most of the cell's ATP through oxidative phosphorylation. They have a double membrane."


def card(q, a, ctx=CTX):
    return {"question": q, "answer": a, "context": ctx}


def test_answer_support():
    assert answer_support("Mitochondria produce ATP", CTX) == 1.0
    assert answer_support("Ribosomes build proteins", CTX) < 0.5
    assert answer_support("", CTX) == 0.0


def test_filter_keeps_good_card():
    kept = filter_cards([card("What do mitochondria produce in the cell?", "Most of the cell's ATP.")], Config())
    assert len(kept) == 1 and kept[0]["support"] >= 0.5


def test_filter_drops_bad_cards():
    cfg = Config()
    bad = [
        card("What do mitochondria produce in the cell", "Most of the cell's ATP."),        # no '?'
        card("What?", "ATP."),                                                              # too short
        card("What organelle makes proteins in the cell?", "Ribosomes assemble proteins."),  # ungrounded
        card("What do mitochondria produce in the cell?", ""),                              # empty answer
    ]
    assert filter_cards(bad, cfg) == []


def test_filter_dedupes_and_limits():
    cards = [
        card("What do mitochondria produce in the cell?", "Most of the cell's ATP."),
        card("What do mitochondria produce in the cell exactly?", "Most of the cell's ATP."),
        card("What kind of membrane do mitochondria have?", "A double membrane."),
    ]
    kept = filter_cards(cards, Config())
    assert len(kept) == 2
    assert len(filter_cards(cards, Config(), limit=1)) == 1


def test_pick_context_windows_without_embeddings():
    sents = [f"Sentence number {i} about topic." for i in range(12)]
    wins = pick_context_windows(sents, None, n=3)
    assert 1 <= len(wins) <= 3 and all(isinstance(w, str) and w for w in wins)
    assert pick_context_windows([], None, 3) == []


def test_unicode_content_tokens_and_answer_support():
    tamil_ctx = "மைட்டோகாண்ட்ரியா செல் ஆற்றலை உற்பத்தி செய்கிறது."
    assert content_tokens(tamil_ctx) == [
        "மைட்டோகாண்ட்ரியா", "செல்", "ஆற்றலை", "உற்பத்தி", "செய்கிறது",
    ]
    assert answer_support("மைட்டோகாண்ட்ரியா ஆற்றலை", tamil_ctx) == 1.0
    assert answer_support("ரைபோசோம் புரதம்", tamil_ctx) < 0.5
    sinhala_ctx = "මයිටොකොන්ඩ්‍රියා ශක්තිය නිපදවයි"
    assert answer_support("මයිටොකොන්ඩ්‍රියා ශක්තිය", sinhala_ctx) > 0.9


def test_stopword_only_answer_lexical_fallback():
    ctx = "The experiment did not produce any improvement."
    assert answer_support("No.", ctx) == 1.0
    assert answer_support("No.", "The experiment improved results.") == 0.0
    assert answer_support("Yes.", "Yes, it did.") == 1.0
    assert answer_support("", ctx) == 0.0


def test_filter_respects_config_word_limits():
    cfg = Config(min_question_words=4, max_question_words=8, min_answer_words=2, max_answer_words=5)
    ctx = "Mitochondria produce ATP through oxidative phosphorylation."
    kept, stats = filter_cards_with_stats([
        card("What produces ATP?", "ATP."),                            # answer too short (1 word)
        card("What produces ATP in the cell?", "Mitochondria produce ATP."),  # ok
        card("What produces ATP in the cell during aerobic respiration?", "Mitochondria produce ATP."),  # q too long
    ], cfg)
    assert len(kept) == 1
    assert stats["candidates"] == 3 and stats["kept"] == 1
    assert stats["filter_profile"] == "standard" and stats["attempts"] == 1
    assert stats["rejected"]["format"] == 2
    assert kept[0]["filter_profile"] == "standard"


def test_filter_handles_malformed_candidates():
    kept, stats = filter_cards_with_stats([
        None,
        "not a dict",
        {"question": 42, "answer": "ATP", "context": CTX},
        {"question": "What produces ATP in the cell?", "context": CTX},
        card("What produces ATP in the cell?", "Most of the cell's ATP."),
    ], Config())
    assert len(kept) == 1
    assert stats["rejected"]["malformed"] == 4


def test_batched_embedding_dedup_records_list_calls():
    embedder = FakeEmbedder()
    embed_fn = lambda texts: embedder.encode(texts)
    cards = [
        card("What do mitochondria produce in the cell?", "Most of the cell's ATP."),
        card("What do mitochondria produce in the cell exactly?", "Most of the cell's ATP."),
        card("What kind of membrane do mitochondria have?", "A double membrane."),
    ]
    kept, stats = filter_cards_with_stats(cards, Config(), embed_fn, limit=3)
    assert len(kept) == 2
    assert stats["rejected"].get("duplicate", 0) == 1
    assert len(embedder.calls) == 1
    assert all(isinstance(batch, list) and all(isinstance(t, str) for t in batch)
               for batch in embedder.calls)
    # all valid candidates are embedded in a single batch; duplicates are filtered after
    assert sum(len(batch) for batch in embedder.calls) == 3


def test_generate_cards_batched_and_metadata():
    sentences = make_sentences(6)
    qa = make_qa_for_sentences(sentences)
    gen = FakeFlashModel(qa, list_capable=True)
    embedder = FakeEmbedder()
    cfg = Config(cards_per_chapter=2, candidate_multiplier=1, min_chapter_sentences=2)
    ctx = " ".join(s["text"] for s in sentences)
    kept, stats = generate_cards_with_stats(
        gen, [ctx], np.zeros((1, 4)), cfg,
        lambda texts: embedder.encode(texts),
    )
    assert stats["attempts"] == 1 and stats["filter_profile"] == "standard"
    assert all(isinstance(c, dict) for c in kept)
    for c in kept:
        assert {"question", "answer", "context", "support", "filter_profile"} <= set(c)
        assert c["filter_profile"] == "standard"
    # question batch first, then answer batch; every call receives a list of prompts
    assert len(gen.calls) >= 2
    assert all(isinstance(batch, list) for batch in gen.calls)
    assert gen.calls[0][0].startswith(Q_PROMPT.split("\n")[0])


def test_generate_cards_single_prompt_fallback():
    sentences = make_sentences(4)
    gen = FakeFlashModel(make_qa_for_sentences(sentences), list_capable=False)
    cfg = Config(cards_per_chapter=1, candidate_multiplier=1)
    cards = generate_cards(gen, [s["text"] for s in sentences], None, cfg)
    assert len(cards) == 1
    assert all(isinstance(p, str) for p in gen.calls[0])


class _FixedResponseFlash:
    """Always emits a short question and a configurable answer (batch-shaped)."""

    def __init__(self, answer):
        self.answer = answer
        self.calls: list[list[str]] = []

    def __call__(self, prompts, **kwargs):
        assert isinstance(prompts, list)
        self.calls.append(prompts)
        if "Write one clear study question" in prompts[0]:
            return [{"generated_text": "What is it?"} for _ in prompts]
        return [{"generated_text": self.answer} for _ in prompts]


def test_zero_card_retry_relaxes_format_but_keeps_grounding():
    sentences = make_sentences(6)
    gen = _FixedResponseFlash("It explains an important Alpha concept.")
    cfg = Config(cards_per_chapter=2, candidate_multiplier=2, min_answer_support=0.5)
    kept, stats = generate_cards_with_stats(
        gen, [s["text"] for s in sentences], None, cfg
    )
    assert len(kept) >= 1
    assert stats["kept"] == len(kept)
    assert stats["attempts"] == 2
    assert stats["filter_profile"] == "relaxed"
    assert stats["candidates"] > cfg.cards_per_chapter * cfg.candidate_multiplier
    assert all(c["filter_profile"] == "relaxed" for c in kept)
    assert all(c["support"] >= cfg.min_answer_support for c in kept)


def test_zero_card_retry_still_enforces_grounding():
    sentences = make_sentences(4)
    gen = _FixedResponseFlash("Zebra quantum banana theorem.")
    cfg = Config(cards_per_chapter=2, candidate_multiplier=1, min_answer_support=0.5)
    kept, stats = generate_cards_with_stats(
        gen, [s["text"] for s in sentences], None, cfg
    )
    assert kept == []
    assert stats["attempts"] == 2
    assert stats["filter_profile"] == "relaxed"
    assert stats["rejected"].get("low_support", 0) > 0


def test_explicit_relaxed_profile_single_attempt():
    sentences = make_sentences(4)
    gen = _FixedResponseFlash("It explains an important Alpha concept.")
    cfg = Config(cards_per_chapter=1, candidate_multiplier=1)
    kept, stats = generate_cards_with_stats(
        gen, [s["text"] for s in sentences], None, cfg, filter_profile="relaxed"
    )
    assert len(kept) == 1
    assert stats["attempts"] == 1 and stats["filter_profile"] == "relaxed"


def test_pick_context_windows_overlap_and_dedup():
    sents = [f"Sentence number {i} about topic." for i in range(8)]
    base = pick_context_windows(sents, None, n=2)
    overlap = pick_context_windows(sents, None, n=12, allow_overlap=True)
    assert len(overlap) > len(base)
    assert len(overlap) == len(set(overlap))
    dup_sents = ["Same text."] * 5
    wins = pick_context_windows(dup_sents, None, n=5, allow_overlap=True)
    assert len(wins) == 1
