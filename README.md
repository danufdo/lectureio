# LectureIO

Turn a lecture, podcast or meeting recording into a **chaptered transcript, per-chapter summaries and flashcards**, by chaining four Hugging Face models. Includes an evaluation harness so every quality claim below is something you measured.

> Live demo: _add your Space link here_ · Results: _fill in after running the evals_

## Architecture

```mermaid
flowchart LR
    A[Audio] --> B["Whisper-small<br/>ASR + timestamps"]
    B --> C["Sentences<br/>(interpolated times)"]
    C --> D["MiniLM embeddings<br/>window similarity<br/>TextTiling depth"]
    D --> E[Chapters]
    E --> F["DistilBART / BART<br/>chapter summaries"]
    E --> G["flan-t5-base<br/>question → answer"]
    G --> H["Filters: format, grounding,<br/>de-duplication"]
    F --> I[Gradio app]
    H --> I
    H --> J[Anki CSV]
```

| Stage | Model | Notes |
|---|---|---|
| Transcribe | `openai/whisper-small` | 30 s chunks with 5 s stride, sentence timestamps interpolated by character count |
| Chapter | `sentence-transformers/all-MiniLM-L6-v2` | similarity of the windows either side of each gap, smoothed, depth-scored, with a minimum chapter length and a minimum depth floor |
| Summarise | `sshleifer/distilbart-cnn-12-6` (or `facebook/bart-large-cnn`) | long chapters are chunked by tokens, then merged |
| Flashcards | `google/flan-t5-base` | one passage per card; question generated first, then answered from the same passage; filtered for grounding and duplicates |

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # also install ffmpeg on your system
pytest -q                              # logic tests, no model downloads needed
```

On Colab, choose a GPU runtime for the transcription step; everything else runs on CPU.

## Workflow

```bash
# 0. put recordings in data/audio/, copy the *.example.json files in data/annotations/ and fill them in
# 1. transcribe once and cache (Whisper is the slow part)
python scripts/transcribe_all.py --audio-dir data/audio --out outputs
# 2. ASR quality
python eval/wer_eval.py
# 3. chaptering: tune on dev lectures, report on test lectures, vs fixed-length baselines
python eval/segmentation_eval.py
# 4. summaries: ROUGE vs your references, vs lead-3 and a second model
python eval/rouge_eval.py
# 5. full pipeline per lecture, then human ratings of summaries and flashcards
python scripts/run_pipeline.py --cached outputs/lecture01.json
python eval/rating_sheet.py make
#    ...fill the `pass` column (1/0) in results/ratings.csv...
python eval/rating_sheet.py score
# 6. demo
python app.py
```

## Quality targets and how each is measured

| Target | Metric | Gate |
|---|---|---|
| Transcription | word accuracy = 1 − WER on clean English excerpts you corrected | ≥ 85% |
| Chaptering | Pk, WindowDiff, boundary F1 (±60 s) on held-out lectures | beats fixed-length chunking |
| Summaries | human pass rate (faithful + states the main point) | ≥ 85% |
| Flashcards | human pass rate (answerable, correct, worth studying) | ≥ 85% |
| ROUGE | ROUGE-1/2/L vs your reference summaries | reported, not gated (abstractive summaries rarely score this high) |

Pass rates are reported with 95% Wilson confidence intervals; with ~50 items the interval is wide, so say how many items you rated.

## Results

_Fill this in from `results/`. Report only numbers you measured, per lecture as well as averaged, and say which lectures were dev and which were test._

## Limitations

_Write these from what you actually observe. Candidates to check:_
- Whisper-small errors on technical vocabulary and names; accuracy drops with noise and accents.
- Sentence timestamps are interpolated, so boundaries are accurate to a few seconds at best.
- Chapter boundaries are subjective; the evaluation uses one annotator (you) on N lectures.
- Summaries can drop or distort details; flashcards are model-generated and filtered, not verified.
- Sinhala/Tamil quality is substantially lower than English (see the write-up).

## Data

_List every recording with its source and licence. See `DATASETS.md`. Audio is not stored in this repo._

## Deploy

See `docs/DEPLOY.md`.
