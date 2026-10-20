"""Word accuracy of the ASR stage against hand-corrected reference excerpts.

Reference excerpts are listed in data/annotations/wer_excerpts.json (see the .example file).
The hypothesis is the cached transcript's sentences that start inside [start, end) seconds,
so run scripts/transcribe_all.py first. Edge sentences can add a little noise to WER; keep
excerpts >= 3 minutes so it is negligible, and note the method in the README.

    python eval/wer_eval.py --excerpts data/annotations/wer_excerpts.json
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lectureio.utils import load_json, save_json  # noqa: E402


def make_normalizer():
    try:
        from transformers.models.whisper.english_normalizer import BasicTextNormalizer

        return BasicTextNormalizer()
    except Exception:
        return lambda s: re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", s.lower())).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--excerpts", default="data/annotations/wer_excerpts.json")
    ap.add_argument("--outputs", default="outputs")
    ap.add_argument("--base-dir", default="data")
    ap.add_argument("--results", default="results/wer.json")
    args = ap.parse_args()

    import jiwer

    norm = make_normalizer()
    excerpts = load_json(args.excerpts)
    rows = []
    for lec_id, ex in excerpts.items():
        if lec_id.startswith("_"):
            continue
        cache = Path(args.outputs) / f"{lec_id}.json"
        if not cache.exists():
            print(f"skip {lec_id}: no cached transcript at {cache}")
            continue
        sents = load_json(cache)["sentences"]
        hyp = " ".join(s["text"] for s in sents if ex["start"] <= s["start"] < ex["end"])
        ref = (Path(args.base_dir) / ex["ref_file"]).read_text(encoding="utf-8")
        ref_n, hyp_n = norm(ref), norm(hyp)
        wer = jiwer.wer(ref_n, hyp_n)
        rows.append({
            "lecture": lec_id, "condition": ex.get("condition", ""), "ref_words": len(ref_n.split()),
            "wer": wer, "word_accuracy": 1 - wer,
        })

    if not rows:
        sys.exit("Nothing to evaluate.")
    print(f"{'lecture':<16}{'condition':<14}{'ref words':>10}{'WER':>8}{'word acc':>10}")
    for r in rows:
        print(f"{r['lecture']:<16}{r['condition']:<14}{r['ref_words']:>10}{r['wer']:>8.3f}{r['word_accuracy']:>10.3f}")
    mean_acc = sum(r["word_accuracy"] for r in rows) / len(rows)
    print(f"\nmean word accuracy: {mean_acc:.3f}   (gate: >= 0.85 on clean English)")
    save_json({"rows": rows, "mean_word_accuracy": mean_acc}, args.results)


if __name__ == "__main__":
    main()
