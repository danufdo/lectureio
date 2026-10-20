"""ROUGE of chapter summaries against your reference summaries.

Summaries are generated for the *gold* chapter spans (not the predicted ones), so this
isolates summariser quality from chaptering errors. A lead-3 baseline is included because
extractive lead sentences are surprisingly strong on lecture-like text.

References file: data/annotations/ref_summaries.json (see the .example file).

    python eval/rouge_eval.py --models sshleifer/distilbart-cnn-12-6 facebook/bart-large-cnn
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lectureio.config import Config  # noqa: E402
from lectureio.summarize import load_summarizer, summarize_text  # noqa: E402
from lectureio.utils import load_json, save_json, split_sentences  # noqa: E402


def span_text(sentences, start, end):
    return " ".join(s["text"] for s in sentences if start <= s["start"] < end)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refs", default="data/annotations/ref_summaries.json")
    ap.add_argument("--outputs", default="outputs")
    ap.add_argument("--models", nargs="+", default=["sshleifer/distilbart-cnn-12-6", "facebook/bart-large-cnn"])
    ap.add_argument("--results", default="results/rouge.json")
    args = ap.parse_args()

    import evaluate

    rouge = evaluate.load("rouge")
    refs = load_json(args.refs)

    items = []  # (lecture, chapter text, reference)
    for lec_id, entries in refs.items():
        if lec_id.startswith("_"):
            continue
        cache = Path(args.outputs) / f"{lec_id}.json"
        if not cache.exists():
            print(f"skip {lec_id}: no cached transcript")
            continue
        sents = load_json(cache)["sentences"]
        for e in entries:
            text = span_text(sents, e["start"], e["end"])
            if text:
                items.append((lec_id, text, e["summary"]))
    if not items:
        sys.exit("No reference chapters matched cached transcripts.")

    references = [r for _, _, r in items]
    results = {}

    lead3 = [" ".join(split_sentences(t)[:3]) for _, t, _ in items]
    results["lead-3 baseline"] = rouge.compute(predictions=lead3, references=references)

    for name in args.models:
        cfg = Config(summarizer_model=name)
        summ = load_summarizer(cfg)
        preds = [summarize_text(summ, t, cfg) for _, t, _ in items]
        results[name] = rouge.compute(predictions=preds, references=references)
        results[name]["predictions"] = preds

    print(f"{len(items)} reference chapters\n")
    print(f"{'system':<36}{'R-1':>8}{'R-2':>8}{'R-L':>8}")
    for name, r in results.items():
        print(f"{name:<36}{r['rouge1']:>8.3f}{r['rouge2']:>8.3f}{r['rougeL']:>8.3f}")
    save_json({"n_chapters": len(items), "results": results}, args.results)


if __name__ == "__main__":
    main()
