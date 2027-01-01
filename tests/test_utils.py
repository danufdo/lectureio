import csv
import math
from unittest.mock import patch

from lectureio.asr import chunks_to_sentences, transcribe
from lectureio.config import Config
from lectureio.export import cards_to_anki_csv
from lectureio.utils import audio_duration, fmt_time, pick_device, save_json, split_sentences
from test_fakes import FakeASR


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


def test_split_sentences_after_lowercase_following_letter():
    assert split_sentences("First sentence. then another one! and a final question? yes") == [
        "First sentence.", "then another one!", "and a final question?", "yes",
    ]
    assert split_sentences("Dr. Smith arrived. e.g. this works.") == [
        "Dr. Smith arrived. e.g. this works.",
    ]
    assert split_sentences("இது ஒரு சோதனை. அது இரண்டாவது.") == [
        "இது ஒரு சோதனை.", "அது இரண்டாவது.",
    ]


def test_save_json_atomic_and_nested(tmp_path):
    target = tmp_path / "nested" / "result.json"
    save_json({"value": [1, 2, "தமிழ்"]}, target)
    assert target.exists()
    assert "தமிழ்" in target.read_text(encoding="utf-8")
    # No leftover temp files in the destination directory.
    assert list(target.parent.iterdir()) == [target]
    save_json({"value": "updated"}, target)
    assert '"updated"' in target.read_text(encoding="utf-8")


def test_audio_duration_checks_ffprobe_returncode():
    with patch("soundfile.info", side_effect=Exception("not a wav")):
        with patch("lectureio.utils.subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stdout = "123.0\n"
            assert audio_duration("bad.mp3") is None
            run.return_value.returncode = 0
            run.return_value.stdout = "N/A\n"
            assert audio_duration("bad.mp3") is None
            run.return_value.stdout = "42.5\n"
            assert audio_duration("bad.mp3") == 42.5
            run.return_value.stdout = "nan\n"
            assert audio_duration("bad.mp3") is None


def test_pick_device_env_override(monkeypatch):
    monkeypatch.setenv("LECTUREIO_DEVICE", "cpu")
    assert pick_device() == -1
    monkeypatch.setenv("LECTUREIO_DEVICE", "cuda")
    assert pick_device() == 0
    monkeypatch.setenv("LECTUREIO_DEVICE", "-1")
    assert pick_device() == -1
    monkeypatch.delenv("LECTUREIO_DEVICE")
    assert pick_device() in (-1, 0)


def test_anki_export_empty_and_creates_parent(tmp_path):
    path = tmp_path / "new_dir" / "empty.csv"
    assert cards_to_anki_csv([], path) == 0
    assert path.exists() and path.read_text(encoding="utf-8") == ""


def test_transcribe_monotonic_with_overlap_and_missing_timestamps():
    asr = FakeASR([
        {"text": "First part.", "timestamp": (0.0, 12.0)},
        {"text": "Overlapping part.", "timestamp": (5.0, 9.0)},
        {"text": "Missing end.", "timestamp": (9.0, None)},
        {"text": "No timestamp at all."},
    ])
    with patch("lectureio.asr.audio_duration", return_value=20.0):
        chunks = transcribe(asr, "fake.wav", Config())
    starts = [c["start"] for c in chunks]
    assert starts == sorted(starts)
    assert all(a["end"] <= b["start"] for a, b in zip(chunks, chunks[1:]))
    assert all(c["end"] <= 20.0 for c in chunks)
    assert all(math.isfinite(c["end"]) for c in chunks)


def test_complete_short_sentences_are_not_merged():
    chunks = [
        {"text": "Yes. No. Done.", "start": 0.0, "end": 3.0},
        {"text": "Next step follows now.", "start": 3.0, "end": 6.0},
    ]
    sents = chunks_to_sentences(chunks)
    assert [s["text"] for s in sents] == ["Yes.", "No.", "Done.", "Next step follows now."]
    assert all(a["end"] <= b["start"] for a, b in zip(sents, sents[1:]))


def test_unpunctuated_chain_respects_hard_word_cap():
    chunks = [
        {"text": " ".join(f"word{i}" for i in range(j * 3, j * 3 + 3)),
         "start": float(j * 3), "end": float((j + 1) * 3)}
        for j in range(20)
    ]
    sents = chunks_to_sentences(chunks)
    assert len(sents) >= 2
    assert all(len(s["text"].split()) <= 40 for s in sents)
    assert all(a["end"] <= b["start"] for a, b in zip(sents, sents[1:]))
