import numpy as np

from lectureio import chaptering as ch


def synthetic_embeddings(blocks=(20, 20, 20), dim=8, noise=0.1, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for t, n in enumerate(blocks):
        base = np.zeros(dim)
        base[t] = 1.0
        for _ in range(n):
            v = base + noise * rng.standard_normal(dim)
            rows.append(v / np.linalg.norm(v))
    return np.array(rows)


def test_finds_topic_changes():
    emb = synthetic_embeddings()
    found = ch.segment_embeddings(emb, window=5, alpha=0.5, min_chapter_sentences=8, smooth_k=1)
    assert len(found) == 2
    assert abs(found[0] - 20) <= 2 and abs(found[1] - 40) <= 2


def test_forced_chapter_count():
    emb = synthetic_embeddings()
    assert len(ch.segment_embeddings(emb, window=5, num_chapters=2)) == 1
    assert len(ch.segment_embeddings(emb, window=5, num_chapters=3)) == 2


def test_min_chapter_length_respected():
    emb = synthetic_embeddings(blocks=(6, 6, 6, 6))
    found = ch.segment_embeddings(emb, window=3, alpha=0.0, min_chapter_sentences=8)
    edges = [0] + found + [len(emb)]
    assert all(b - a >= 8 for a, b in zip(edges, edges[1:]))


def test_homogeneous_text_gives_no_boundaries():
    emb = synthetic_embeddings(blocks=(40,))
    assert ch.segment_embeddings(emb, window=5, alpha=1.5, min_chapter_sentences=8) == []


def test_tiny_inputs_do_not_crash():
    assert ch.segment_embeddings(np.zeros((0, 4))) == []
    assert ch.segment_embeddings(np.ones((1, 4))) == []
    assert ch.depth_scores(np.zeros(0)).size == 0


def test_fixed_baselines():
    assert ch.fixed_sentence_boundaries(100, 25) == [25, 50, 75]
    assert ch.fixed_sentence_boundaries(105, 25) == [25, 50, 75]  # tiny trailing chunk dropped
    sents = [{"text": "x", "start": float(i * 10), "end": float(i * 10 + 10)} for i in range(100)]
    cuts = ch.fixed_time_boundaries(sents, 300)
    assert cuts == [30, 60, 90]


def test_build_chapters():
    sents = [{"text": f"s{i}", "start": float(i), "end": float(i + 1)} for i in range(10)]
    chapters = ch.build_chapters(sents, [4, 7])
    assert [c["first_sentence"] for c in chapters] == [0, 4, 7]
    assert [c["last_sentence"] for c in chapters] == [3, 6, 9]
    assert chapters[1]["start"] == 4.0 and chapters[1]["end"] == 7.0
    assert ch.build_chapters([], []) == []


def test_exact_num_chapters_one_means_no_boundaries():
    emb = synthetic_embeddings()
    assert ch.segment_embeddings(emb, window=5, num_chapters=1) == []
    assert ch.segment_embeddings(emb, window=5, num_chapters=0) == []
    assert ch.segment_embeddings(emb, window=5, num_chapters=-3) == []


def test_exact_num_chapters_achievable_with_tight_spacing():
    emb = synthetic_embeddings(blocks=(6, 6, 6, 6, 6, 6))
    for k in (2, 3, 4, 6):
        bounds = ch.segment_embeddings(
            emb, window=3, num_chapters=k, min_chapter_sentences=8
        )
        assert len(bounds) == k - 1
        assert bounds == sorted(set(bounds))
        assert all(0 < b < len(emb) for b in bounds)


def test_exact_num_chapters_capped_by_available_gaps():
    emb = synthetic_embeddings(blocks=(10,))
    bounds = ch.segment_embeddings(emb, window=3, num_chapters=50)
    assert len(bounds) == 9
    assert bounds == list(range(1, 10))


def test_build_chapters_filters_invalid_boundaries():
    sents = [{"text": f"s{i}", "start": float(i), "end": float(i + 1)} for i in range(6)]
    chapters = ch.build_chapters(sents, [0, 3, 3, 6, -2, 2])
    assert [c["first_sentence"] for c in chapters] == [0, 2, 3]
    assert [c["last_sentence"] for c in chapters] == [1, 2, 5]
    assert all(c["text"].strip() for c in chapters)
