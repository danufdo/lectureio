from lectureio.config import Config
from lectureio.summarize import chunk_by_tokens, summarize_text
from test_fakes import FakeSummarizer, FakeTokenizer


def test_short_chapter_passthrough():
    cfg = Config(min_words_to_summarize=60)
    summarizer = FakeSummarizer()
    text = "Short chapter text that stays untouched."
    assert summarize_text(summarizer, text, cfg) == text
    assert summarizer.calls == []


def test_chunk_by_tokens_splits_oversized_single_sentence():
    summarizer = FakeSummarizer(FakeTokenizer(mode="word"))
    text = " ".join(f"word{i}" for i in range(100))
    chunks = chunk_by_tokens(summarizer, text, max_tokens=12)
    assert len(chunks) >= 8
    assert all(len(summarizer.tokenizer(c)["input_ids"]) <= 12 for c in chunks)
    assert " ".join(chunks) == text


def test_summarize_never_exceeds_model_input_budget():
    cfg = Config(
        min_words_to_summarize=10,
        summary_max_input_tokens=15,
        summary_max_len=10,
        summary_min_len=3,
    )
    summarizer = FakeSummarizer(FakeTokenizer(mode="word"))
    # One huge unpunctuated sentence plus multiple long sentences.
    text = (" ".join(f"topicA{i}" for i in range(25)) + ". "
            + " ".join(f"topicB{i}" for i in range(20)) + ". "
            + " ".join(f"topicC{i}" for i in range(20)) + ". "
            + " ".join(f"topicD{i}" for i in range(20)) + ".")
    result = summarize_text(summarizer, text, cfg)
    assert result
    assert summarizer.calls
    assert all(len(summarizer.tokenizer(c)["input_ids"]) <= cfg.summary_max_input_tokens
               for c in summarizer.calls)


def test_merge_includes_later_partials_and_stops_when_no_shrink():
    cfg = Config(
        min_words_to_summarize=10,
        summary_max_input_tokens=12,
        summary_max_len=10,
        summary_min_len=3,
    )
    chunks_text = " ".join(f"segment{i} alpha beta" for i in range(6))
    shrinker = FakeSummarizer(FakeTokenizer(mode="word"), shrink=True)
    summarize_text(shrinker, chunks_text, cfg)
    assert len(shrinker.calls) > 2  # chunk summaries were merged in bounded groups

    non_shrinker = FakeSummarizer(FakeTokenizer(mode="word"), shrink=False)
    out = summarize_text(non_shrinker, chunks_text, cfg)
    assert out  # terminates without infinite loop
    assert len(non_shrinker.calls) <= 20
    # Later segments are not silently truncated away.
    assert "segment5" in out or "segment5" in " ".join(non_shrinker.calls[-1])
