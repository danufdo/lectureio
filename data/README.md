# Data folder

```
data/
  audio/                 your recordings (git-ignored): lecture01.mp3, lecture02.mp3, ...
  ref_transcripts/       hand-corrected excerpts for WER (committed; these are YOUR work)
  annotations/
    gold_chapters.json   hand-made chapter boundaries + dev/test split
    wer_excerpts.json    which excerpt of which lecture each reference file covers
    ref_summaries.json   your reference summaries per gold chapter
```

Start from the `*.example.json` files. See `../DATASETS.md` for where to download recordings and how to prepare audio.

## Annotation tips (this is the part that makes the evaluation credible)

- **Chapters:** listen/skim at 2x and note the second where the speaker *starts a new topic*. Aim for one chapter per 5-12 minutes. Do not look at the model's output first, or you will bias your labels toward it.
- **Dev/test:** tune only on `dev`. Keep at least 2 lectures as `test` and do not touch them until your settings are frozen.
- **WER excerpts:** correct Whisper's draft rather than typing from scratch, but listen to every word. Keep numbers as digits and spell out nothing the model wouldn't.
- **Summaries:** 2-3 sentences, in your own words, covering the chapter's main point.
- **Licences:** only use recordings you made or that carry a licence allowing this use. Keep a note of each source and licence in the README.
