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


def pk(ref_labels: np.ndarray, hyp_labels: np.ndarray, k: int | None = None) -> float:
    k = k or default_k(ref_labels)
    n = len(ref_labels)
    if n <= k:
        return 0.0
    errors = 0
    for i in range(n - k):
        ref_same = ref_labels[i] == ref_labels[i + k]
        hyp_same = hyp_labels[i] == hyp_labels[i + k]
        errors += int(ref_same != hyp_same)
    return errors / (n - k)


def window_diff(ref_labels: np.ndarray, hyp_labels: np.ndarray, k: int | None = None) -> float:
    k = k or default_k(ref_labels)
    n = len(ref_labels)
    if n <= k:
        return 0.0
    errors = 0
    for i in range(n - k):
        ref_b = int(ref_labels[i + k]) - int(ref_labels[i])
        hyp_b = int(hyp_labels[i + k]) - int(hyp_labels[i])
        errors += int(ref_b != hyp_b)
    return errors / (n - k)


def boundary_prf(ref: list[float], hyp: list[float], tol: float = 60.0) -> dict:
    """One-to-one boundary matching within +/- `tol` seconds."""
    ref_s, hyp_s = sorted(ref), sorted(hyp)
    used: set[int] = set()
    matched = 0
    for r in ref_s:
        best, best_d = None, None
        for j, h in enumerate(hyp_s):
            if j in used:
                continue
            d = abs(h - r)
            if d <= tol and (best_d is None or d < best_d):
                best, best_d = j, d
        if best is not None:
            used.add(best)
            matched += 1
    precision = matched / len(hyp_s) if hyp_s else (1.0 if not ref_s else 0.0)
    recall = matched / len(ref_s) if ref_s else (1.0 if not hyp_s else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def score_segmentation(
    ref_boundaries: list[float], hyp_boundaries: list[float], duration: float,
    tol: float = 60.0, step: float = 1.0,
) -> dict:
    ref_l = boundaries_to_labels(ref_boundaries, duration, step)
    hyp_l = boundaries_to_labels(hyp_boundaries, duration, step)
    k = default_k(ref_l)
    out = {"pk": pk(ref_l, hyp_l, k), "windowdiff": window_diff(ref_l, hyp_l, k)}
    out.update({f"boundary_{key}": v for key, v in boundary_prf(ref_boundaries, hyp_boundaries, tol).items()})
    out["n_hyp"] = len(hyp_boundaries)
    out["n_ref"] = len(ref_boundaries)
    return out
