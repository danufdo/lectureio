import csv

from lectureio.asr import chunks_to_sentences
from lectureio.export import cards_to_anki_csv
from lectureio.utils import fmt_time, split_sentences


def test_split_sentences_handles_abbreviations():
    out = split_sentences("Dr. Smith explained the result. Then we moved on! Any questions?")
    assert out == ["Dr. Smith explained the result.", "Then we moved on!", "Any questions?"]


def test_split_sentences_non_latin():
    out = split_sentences("இது ஒரு சோதனை. இது இரண்டாவது வாக்கியம்.")
    assert len(out) == 2


def test_chunks_to_sentences_timestamps_and_merging():
    chunks = [
        {"text": "We start with the basics of sorting and why it matters in practice. Next, consider", "start": 0.0, "end": 10.0},
        {"text": "the cost of comparisons in the worst case. Done.", "start": 10.0, "end": 20.0},
    ]
    sents = chunks_to_sentences(chunks)
    # the unfinished "Next, consider" is joined with its continuation in the next chunk
    assert any("Next, consider the cost of comparisons" in s["text"] for s in sents)
    starts = [s["start"] for s in sents]
    assert starts == sorted(starts) and starts[0] == 0.0
    assert all(s["end"] >= s["start"] for s in sents)


def test_fmt_time():
    assert fmt_time(65) == "01:05"
    assert fmt_time(3725) == "1:02:05"
    assert fmt_time(-5) == "00:00"


def test_anki_export(tmp_path):
    chapters = [
        {"id": 1, "cards": [{"question": "Q1?", "answer": "A1"}, {"question": "Q2?", "answer": "A2, with comma"}]},
        {"id": 2, "cards": []},
    ]
    path = tmp_path / "cards.csv"
    assert cards_to_anki_csv(chapters, path) == 2
    rows = list(csv.reader(path.open(encoding="utf-8")))
    assert rows[1] == ["Q2?", "A2, with comma", "LectureIO chapter_1"]
