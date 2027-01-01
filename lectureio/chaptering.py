"""TextTiling-style topic segmentation on sentence embeddings.

Steps: embed sentences -> similarity between the windows either side of every gap
-> smooth -> depth score per gap -> pick the deepest valleys (with a minimum chapter
length). Everything after the embedding step is plain numpy so it can be unit-tested
and swept quickly during evaluation.
"""

import numpy as np


def load_embedder(model_name: str):
    from sentence_transformers import SentenceTransformer

    from .utils import pick_device

    return SentenceTransformer(model_name, device="cuda" if pick_device() == 0 else "cpu")


def embed_texts(embedder, texts: list[str]) -> np.ndarray:
    if not texts:
        return np.zeros((0, 1))
    return np.asarray(
        embedder.encode(texts, normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    )


def gap_similarities(emb: np.ndarray, window: int) -> np.ndarray:
    """sims[g-1] = cosine(mean of `window` sentences before gap g, mean of `window` after)."""
    emb = np.asarray(emb)
    n = len(emb)
    if n < 2:
        return np.zeros(0)
    sims = np.zeros(n - 1)
    for g in range(1, n):
        left = emb[max(0, g - window):g].mean(axis=0)
        right = emb[g:g + window].mean(axis=0)
        denom = np.linalg.norm(left) * np.linalg.norm(right)
        sims[g - 1] = float(left @ right / denom) if denom > 0 else 0.0
    return sims


def smooth_scores(x: np.ndarray, k: int) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    if k <= 0 or len(x) < 3:
        return x
    kernel = np.ones(2 * k + 1) / (2 * k + 1)
    padded = np.pad(x, (k, k), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def depth_scores(sims: np.ndarray) -> np.ndarray:
    """TextTiling depth: how far each valley sits below the peaks on both sides."""
    sims = np.asarray(sims, dtype=float)
    depths = np.zeros_like(sims)
    n = len(sims)
    for i in range(n):
        left = i
        while left > 0 and sims[left - 1] >= sims[left]:
            left -= 1
        right = i
        while right < n - 1 and sims[right + 1] >= sims[right]:
            right += 1
        depths[i] = (sims[left] - sims[i]) + (sims[right] - sims[i])
    return depths


def pick_boundaries(
    depths: np.ndarray,
    alpha: float = 0.5,
    min_chapter_sentences: int = 8,
    num_chapters: int | None = None,
    min_depth: float = 0.05,
) -> list[int]:
    """Return sorted sentence indices at which a new chapter starts.

    Gap g (0-based in `depths`) lies between sentence g and g+1, so it yields boundary g+1.
    The relative threshold (mean + alpha*std) alone always finds "outlier" valleys, even in
    homogeneous text, so `min_depth` adds an absolute floor. It is ignored when an exact
    `num_chapters` is requested.
    """
    depths = np.asarray(depths, dtype=float)
    n_gaps = len(depths)
    if n_gaps == 0:
        return []
    n_sent = n_gaps + 1
    order = np.argsort(-depths, kind="stable")
    min_sep = max(1, int(min_chapter_sentences))

    if num_chapters is not None:
        target = min(max(int(num_chapters) - 1, 0), n_gaps)
        if target == 0:
            return []
        # First pick the deepest gaps respecting the minimum chapter spacing.
        spaced: list[int] = []
        for g in order:
            s = int(g) + 1
            if s < min_sep or n_sent - s < min_sep:
                continue
            if any(abs(s - c) < min_sep for c in spaced):
                continue
            spaced.append(s)
            if len(spaced) >= target:
                return sorted(spaced)
        # Not enough well-spaced gaps: fill with the next deepest valid interior gaps
        # so the requested count is achievable whenever enough sentences exist.
        chosen = set(spaced)
        for g in order:
            s = int(g) + 1
            if 1 <= s <= n_gaps:
                chosen.add(s)
                if len(chosen) >= target:
                    break
        return sorted(chosen)

    threshold = max(depths.mean() + alpha * depths.std(), min_depth)
    chosen_spaced: list[int] = []
    for g in order:
        if depths[g] <= threshold:
            break
        s = int(g) + 1
        if s < min_sep or n_sent - s < min_sep:
            continue
        if any(abs(s - c) < min_sep for c in chosen_spaced):
            continue
        chosen_spaced.append(s)
    return sorted(chosen_spaced)


def segment_embeddings(
    emb: np.ndarray,
    window: int = 6,
    alpha: float = 0.5,
    min_chapter_sentences: int = 8,
    smooth_k: int = 1,
    num_chapters: int | None = None,
    min_depth: float = 0.05,
) -> list[int]:
    sims = smooth_scores(gap_similarities(emb, window), smooth_k)
    return pick_boundaries(depth_scores(sims), alpha, min_chapter_sentences, num_chapters, min_depth)


def fixed_sentence_boundaries(n_sentences: int, size: int) -> list[int]:
    """Baseline: a boundary every `size` sentences (drop a tiny trailing chunk)."""
    cuts = list(range(size, n_sentences, size))
    if cuts and n_sentences - cuts[-1] < size / 2:
        cuts.pop()
    return cuts


def fixed_time_boundaries(sentences: list[dict], seconds: float) -> list[int]:
    """Baseline: a boundary roughly every `seconds` of audio (as sentence indices)."""
    cuts: list[int] = []
    next_cut = seconds
    for i, s in enumerate(sentences):
        if i > 0 and s["start"] >= next_cut:
            cuts.append(i)
            while next_cut <= s["start"]:
                next_cut += seconds
    return cuts


def build_chapters(sentences: list[dict], boundaries: list[int]) -> list[dict]:
    if not sentences:
        return []
    valid = sorted({
        int(b) for b in boundaries
        if isinstance(b, (int, np.integer)) and 1 <= int(b) < len(sentences)
    })
    starts = [0] + valid
    ends = valid + [len(sentences)]
    chapters = []
    for i, (a, b) in enumerate(zip(starts, ends), start=1):
        seg = sentences[a:b]
        chapters.append(
            {
                "id": i,
                "start": seg[0]["start"],
                "end": seg[-1]["end"],
                "first_sentence": a,
                "last_sentence": b - 1,
                "text": " ".join(s["text"] for s in seg),
            }
        )
    return chapters
