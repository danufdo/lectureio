# Deploying to a free Hugging Face Space

1. Create a Space at https://huggingface.co/new-space → SDK **Gradio**, hardware **CPU basic**.
2. Push this repo's contents to the Space (or link a GitHub repo). The Space's `README.md` must start with this block, so put it at the top of the file the Space reads (keep your project README below it, or use a separate Space repo):

```yaml
---
title: LectureIO
emoji: 🎧
colorFrom: indigo
colorTo: blue
sdk: gradio
app_file: app.py
pinned: false
---
```

3. Add a `packages.txt` file containing one line, `ffmpeg`, so mp3/m4a decoding works.
4. Remove `pytest` from `requirements.txt` in the Space copy to speed up builds.

## Expect it to be slow on free CPU

whisper-small + BART + flan-t5 on shared CPU can take longer than the audio itself. `app.py` caps uploads at 20 minutes (`MAX_MIN`). Options if it is too slow:

- Lower `MAX_MIN` to 10 and ship a pre-computed example next to the live demo.
- Swap in `distil-whisper/distil-small.en` (English only) or `faster-whisper` for ASR.
- Switch the summariser to `sshleifer/distilbart-cnn-12-6` (already the default) rather than bart-large-cnn.
- Show cached example results when the visitor clicks "Try an example", so recruiters see output instantly.

The first request after the Space wakes up downloads models, which adds a minute or two. Say so in the UI.
