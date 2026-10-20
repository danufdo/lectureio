"""Compare embedding-based chaptering with fixed-length chunking against hand-made chapters.

Protocol (so the reported numbers are honest):
  * Gold file marks each lecture as split="dev" or split="test".
  * The semantic method's hyper-parameters (window, alpha, min chapter length) are tuned on
    dev lectures only, by mean WindowDiff.
  * Everything is reported on test lectures. If there are no test lectures the script says so
    loudly, because tuning and scoring on the same data overstates performance.
  * Baselines: fixed 5-min / 10-min chunks, a fixed-length oracle that is told the true mean
    chapter length (a deliberately strong baseline), and random boundaries with the true count.

    python eval/segmentation_eval.py --gold data/annotations/gold_chapters.json
"""

import argparse
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lectureio import chaptering as ch  # noqa: E402
from lectureio.config import Config  # noqa: E402
from lectureio.metrics import score_segmentation  # noqa: E402
from lectureio.utils import load_json, save_json  # noqa: E402

GRID = {
    "window": [3, 5, 8, 12],
    "alpha": [0.0, 0.25, 0.5, 0.75, 1.0, 1.5],
    "min_chapter_sentences": [5, 8, 12],
    "min_depth": [0.0, 0.05, 0.1],
}


def to_seconds(sents, idxs):
    return [sents[i]["start"] for i in idxs]


def load_lectures(gold, outputs, embedder):
    lectures = {}
    for lec_id, g in gold.items():
        if lec_id.startswith("_"):
            continue
        cache = Path(outputs) / f"{lec_id}.json"
        if not cache.exists():
            print(f"skip {lec_id}: no cached transcript")
            continue
        sents = load_json(cache)["sentences"]
        emb = ch.embed_texts(embedder, [s["text"] for s in sents])
        lectures[lec_id] = {"gold": g, "sents": sents, "emb": emb}
    return lectures


def score(lec, hyp_idx):
    g = lec["gold"]
    return score_segmentation(g["boundaries_sec"], to_seconds(lec["sents"], hyp_idx), g["duration_sec"])


def tune(dev):
    best, best_wd = None, float("inf")
    for w, a, m, d in itertools.product(
        GRID["window"], GRID["alpha"], GRID["min_chapter_sentences"], GRID["min_depth"]
    ):
        wds = [
            score(lec, ch.segment_embeddings(
                lec["emb"], window=w, alpha=a, min_chapter_sentences=m, min_depth=d))["windowdiff"]
            for lec in dev
        ]
        mean_wd = float(np.mean(wds))
        if mean_wd < best_wd:
            best = {"window": w, "alpha": a, "min_chapter_sentences": m, "min_depth": d}
            best_wd = mean_wd
    return best, best_wd


def evaluate_methods(lec, params):
    g = lec["gold"]
    sents = lec["sents"]
    n_ref = len(g["boundaries_sec"])
    mean_len = g["duration_sec"] / (n_ref + 1)
    out = {"semantic (tuned)": score(lec, ch.segment_embeddings(lec["emb"], **params))}
    out["fixed 5 min"] = score(lec, ch.fixed_time_boundaries(sents, 300))
    out["fixed 10 min"] = score(lec, ch.fixed_time_boundaries(sents, 600))
    out["fixed (oracle length)"] = score(lec, ch.fixed_time_boundaries(sents, mean_len))
    rng = np.random.default_rng(0)
    runs = []
    for _ in range(20):
        k = min(n_ref, len(sents) - 1)
        idx = sorted(rng.choice(np.arange(1, len(sents)), size=k, replace=False).tolist()) if k > 0 else []
        runs.append(score(lec, idx))
    out["random (true count)"] = {key: float(np.mean([r[key] for r in runs])) for key in runs[0]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default="data/annotations/gold_chapters.json")
    ap.add_argument("--outputs", default="outputs")
    ap.add_argument("--results", default="results/segmentation")
    args = ap.parse_args()

    cfg = Config()
    embedder = ch.load_embedder(cfg.embed_model)
    lectures = load_lectures(load_json(args.gold), args.outputs, embedder)
    dev = [l for l in lectures.values() if l["gold"].get("split") == "dev"]
    test = [l for l in lectures.values() if l["gold"].get("split") == "test"]
    if not dev:
        sys.exit("Need at least one lecture with split='dev' to tune on.")
    if not test:
        print("WARNING: no test lectures. Scoring on the dev lectures used for tuning -> optimistic.\n")
        test = dev

    params, dev_wd = tune(dev)
    print(f"Tuned on {len(dev)} dev lecture(s): {params}  (dev WindowDiff {dev_wd:.3f})\n")

    names = [k for k, v in lectures.items() if v in test]
    per_lecture = {n: evaluate_methods(lectures[n], params) for n in names}
    methods = list(next(iter(per_lecture.values())).keys())

    lines = [f"Tuned params: {params}", "", "| Method | Pk ↓ | WindowDiff ↓ | Boundary F1 (±60s) ↑ |", "|---|---|---|---|"]
    summary = {}
    for m in methods:
        vals = {key: float(np.mean([per_lecture[n][m][key] for n in names])) for key in ("pk", "windowdiff", "boundary_f1")}
        summary[m] = vals
        lines.append(f"| {m} | {vals['pk']:.3f} | {vals['windowdiff']:.3f} | {vals['boundary_f1']:.3f} |")
    lines += ["", f"Evaluated on {len(names)} lecture(s): {', '.join(names)}"]
    text = "\n".join(lines)
    print(text)

    Path(args.results).parent.mkdir(parents=True, exist_ok=True)
    Path(args.results + ".md").write_text(text + "\n", encoding="utf-8")
    save_json({"params": params, "summary": summary, "per_lecture": per_lecture}, args.results + ".json")


if __name__ == "__main__":
    main()
