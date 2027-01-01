import numpy as np

from lectureio.metrics import (
    boundaries_to_labels, boundary_prf, pk, score_segmentation, window_diff,
)


def test_labels():
    labels = boundaries_to_labels([3, 6], duration=10, step=1.0)
    assert labels.tolist() == [0, 0, 0, 1, 1, 1, 2, 2, 2, 2]


def test_perfect_hypothesis_scores_zero():
    s = score_segmentation([300, 600], [300, 600], duration=900)
    assert s["pk"] == 0 and s["windowdiff"] == 0 and s["boundary_f1"] == 1.0


def test_missing_boundaries_are_penalised():
    s = score_segmentation([300, 600], [], duration=900)
    assert s["pk"] > 0.2 and s["windowdiff"] > 0.2
    assert s["boundary_recall"] == 0.0


def test_near_miss_beats_far_miss():
    near = score_segmentation([300], [330], duration=900)
    far = score_segmentation([300], [700], duration=900)
    assert near["pk"] < far["pk"]
    assert near["boundary_f1"] == 1.0 and far["boundary_f1"] == 0.0


def test_boundary_prf_one_to_one_matching():
    r = boundary_prf([100, 200], [105, 400], tol=60)
    assert r["precision"] == 0.5 and r["recall"] == 0.5
    # one hypothesis boundary cannot satisfy two reference boundaries
    r2 = boundary_prf([100, 130], [115], tol=60)
    assert r2["recall"] == 0.5


def test_no_boundaries_anywhere():
    s = score_segmentation([], [], duration=600)
    assert s["pk"] == 0 and s["boundary_f1"] == 1.0


def test_pk_windowdiff_basic():
    ref = np.array([0, 0, 0, 1, 1, 1])
    assert pk(ref, ref, k=2) == 0 and window_diff(ref, ref, k=2) == 0
    hyp = np.zeros(6, dtype=int)
    assert pk(ref, hyp, k=2) > 0 and window_diff(ref, hyp, k=2) > 0


def test_boundary_prf_maximum_cardinality_matching():
    # Greedy nearest-first matches 100->110 and leaves 150 unmatched (PRF 0.5).
    # Maximum one-to-one matching yields 100->45 and 150->110 (PRF 1.0).
    r = boundary_prf([100, 150], [45, 110], tol=60)
    assert r == {"precision": 1.0, "recall": 1.0, "f1": 1.0}


def test_pk_windowdiff_explicit_k_zero_and_short_nonperfect():
    ref = np.array([0, 0, 1, 1])
    hyp = np.array([0, 1, 1, 1])
    assert pk(ref, ref, k=0) == 0 and window_diff(ref, ref, k=0) == 0
    assert pk(ref, hyp, k=0) > 0 and window_diff(ref, hyp, k=0) > 0
    # Identical short sequences always score 0 even with a large k.
    assert pk(ref, ref, k=10) == 0 and window_diff(ref, ref, k=10) == 0
    assert pk(ref, hyp, k=10) > 0 and window_diff(ref, hyp, k=10) > 0


def test_score_segmentation_ignores_out_of_range_boundaries():
    clean = score_segmentation([300, 600], [300, 600], duration=900)
    noisy = score_segmentation([0, 300, 600, 900, 1200], [0, 300, 600, 900], duration=900)
    assert noisy == clean
    assert noisy["n_ref"] == 2 and noisy["n_hyp"] == 2
