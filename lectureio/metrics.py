"""Segmentation metrics: Pk, WindowDiff (lower is better) and boundary P/R/F1 (higher is better)."""

import math

import numpy as np


def boundaries_to_labels(boundaries_sec: list[float], duration: float, step: float = 1.0) -> np.ndarray:
    """Segment id for every `step`-second slot; the id increases after each boundary."""
    n = max(int(math.ceil(duration / step)), 1)
    times = np.arange(n) * step
    b = np.asarray(sorted(x for x in boundaries_sec if 0 < x < duration), dtype=float)
    if len(b) == 0:
        return np.zeros(n, dtype=int)
    return np.searchsorted(b, times + 1e-9, side="right").astype(int)


def default_k(ref_labels: np.ndarray) -> int:
    """Half the mean reference segment length, as in the standard definition."""
    n_segments = int(ref_labels.max()) + 1
    return max(int(round(len(ref_labels) / (2 * n_segments))), 1)


def _short_mismatch(ref_labels: np.ndarray, hyp_labels: np.ndarray) -> float:
    ref_labels = np.asarray(ref_labels)
    hyp_labels = np.asarray(hyp_labels)
    if np.array_equal(ref_labels, hyp_labels):
        return 0.0
    return float(np.mean(ref_labels != hyp_labels)) if ref_labels.size else 0.0


def pk(ref_labels: np.ndarray, hyp_labels: np.ndarray, k: int | None = None) -> float:
    k = default_k(ref_labels) if k is None else max(1, int(k))
    n = len(ref_labels)
    if n <= k:
        return _short_mismatch(ref_labels, hyp_labels)
    errors = 0
    for i in range(n - k):
        ref_same = ref_labels[i] == ref_labels[i + k]
        hyp_same = hyp_labels[i] == hyp_labels[i + k]
        errors += int(ref_same != hyp_same)
    return errors / (n - k)


def window_diff(ref_labels: np.ndarray, hyp_labels: np.ndarray, k: int | None = None) -> float:
    k = default_k(ref_labels) if k is None else max(1, int(k))
    n = len(ref_labels)
    if n <= k:
        return _short_mismatch(ref_labels, hyp_labels)
    errors = 0
    for i in range(n - k):
        ref_b = int(ref_labels[i + k]) - int(ref_labels[i])
        hyp_b = int(hyp_labels[i + k]) - int(hyp_labels[i])
        errors += int(ref_b != hyp_b)
    return errors / (n - k)


def _max_matching(ref_s: list[float], hyp_s: list[float], tol: float) -> int:
    """Maximum-cardinality one-to-one matching via augmenting paths."""
    adj = [[j for j, h in enumerate(hyp_s) if abs(h - r) <= tol] for r in ref_s]
    match_hyp = [-1] * len(hyp_s)

    def augment(i: int, seen: set[int]) -> bool:
        for j in adj[i]:
            if j in seen:
                continue
            seen.add(j)
            if match_hyp[j] == -1 or augment(match_hyp[j], seen):
                match_hyp[j] = i
                return True
        return False

    return sum(1 for i in range(len(ref_s)) if augment(i, set()))


def boundary_prf(ref: list[float], hyp: list[float], tol: float = 60.0) -> dict:
    """One-to-one maximum-cardinality boundary matching within +/- `tol` seconds."""
    ref_s, hyp_s = sorted(ref), sorted(hyp)
    matched = _max_matching(ref_s, hyp_s, tol)
    precision = matched / len(hyp_s) if hyp_s else (1.0 if not ref_s else 0.0)
    recall = matched / len(ref_s) if ref_s else (1.0 if not hyp_s else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def score_segmentation(
    ref_boundaries: list[float], hyp_boundaries: list[float], duration: float,
    tol: float = 60.0, step: float = 1.0,
) -> dict:
    ref_b = sorted(x for x in ref_boundaries if 0 < x < duration)
    hyp_b = sorted(x for x in hyp_boundaries if 0 < x < duration)
    ref_l = boundaries_to_labels(ref_b, duration, step)
    hyp_l = boundaries_to_labels(hyp_b, duration, step)
    k = default_k(ref_l)
    out = {"pk": pk(ref_l, hyp_l, k), "windowdiff": window_diff(ref_l, hyp_l, k)}
    out.update({f"boundary_{key}": v for key, v in boundary_prf(ref_b, hyp_b, tol).items()})
    out["n_hyp"] = len(hyp_b)
    out["n_ref"] = len(ref_b)
    return out
