"""Human rating sheets for summaries and flashcards, plus pass-rate scoring with confidence intervals.

    python eval/rating_sheet.py make  --outputs outputs --out results/ratings.csv
    # open the CSV, fill the `pass` column with 1 (good) or 0 (bad), add notes
    python eval/rating_sheet.py score --sheet results/ratings.csv

Rubric (write it in your README):
  summary  -> pass = faithful to the chapter text (no invented claims) AND states the main point.
  flashcard-> pass = answerable from the lecture, answer is correct, and worth studying.
"""

import argparse
import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lectureio.utils import load_json  # noqa: E402

FIELDS = ["lecture", "chapter", "kind", "source_text", "model_output", "pass", "notes"]


def wilson(passes: int, n: int, z: float = 1.96):
    if n == 0:
        return 0.0, 0.0
    p = passes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def make(outputs: str, out: str):
    rows = []
    for f in sorted(Path(outputs).glob("*.full.json")):
        lec = f.name.replace(".full.json", "")
        for c in load_json(f)["chapters"]:
            rows.append({"lecture": lec, "chapter": c["id"], "kind": "summary",
                         "source_text": c["text"][:1500], "model_output": c["summary"], "pass": "", "notes": ""})
            for card in c.get("cards", []):
                rows.append({"lecture": lec, "chapter": c["id"], "kind": "flashcard",
                             "source_text": card["context"], "model_output": f"Q: {card['question']}\nA: {card['answer']}",
                             "pass": "", "notes": ""})
    if not rows:
        sys.exit("No *.full.json files found. Run scripts/run_pipeline.py first.")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {out}")


def score(sheet: str):
    with open(sheet, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for kind in ("summary", "flashcard"):
        rated = [r for r in rows if r["kind"] == kind and r["pass"].strip() in ("0", "1")]
        total = len([r for r in rows if r["kind"] == kind])
        if not rated:
            print(f"{kind}: no rated rows yet ({total} total)")
            continue
        passes = sum(r["pass"].strip() == "1" for r in rated)
        lo, hi = wilson(passes, len(rated))
        verdict = "MEETS 85% gate" if lo >= 0.85 else ("point estimate >= 85%, CI includes lower values" if passes / len(rated) >= 0.85 else "below gate")
        print(f"{kind}: {passes}/{len(rated)} = {passes / len(rated):.1%}  (95% CI {lo:.1%}-{hi:.1%})  -> {verdict}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--outputs", default="outputs")
    m.add_argument("--out", default="results/ratings.csv")
    s = sub.add_parser("score")
    s.add_argument("--sheet", default="results/ratings.csv")
    a = ap.parse_args()
    make(a.outputs, a.out) if a.cmd == "make" else score(a.sheet)
