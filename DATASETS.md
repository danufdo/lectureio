# Where to get recordings and speech data

I couldn't download anything from the sandbox where I built this (network is allowlisted), so these are links to open and download yourself. Everything below was found via search on 2026-10-20; I checked the listings, not the downloads, so confirm licence and file formats on each page before relying on them.

## 1. Lecture recordings (the core of your evaluation set)

Use these for chaptering, summaries and flashcards. You hand-chapter 5 of them.

| Source | What you get | Licence | Link |
|---|---|---|---|
| **MIT OpenCourseWare** | Full video/audio lectures for many courses. Course pages list "Free Downloads" from the Internet Archive. | CC BY-NC-SA (non-commercial, share-alike, attribute MIT) | https://ocw.mit.edu |
| MIT 18.06SC Linear Algebra (video, Internet Archive) | Clean, single-speaker maths lectures | CC BY-NC-SA | https://archive.org/details/MIT18.06SCF11 and https://archive.org/details/MIT18.06S05_MP4/ |
| MIT 9.20 Animal Behavior (audio lectures, 2005) | Audio-only lectures, ready to use. Pages link to the Internet Archive for the track. | CC BY-NC-SA | https://dspace.mit.edu/bitstream/handle/1721.1/89824/9-20-fall-2005/contents/audio-lectures/lecture-1/index.htm (change `lecture-1` to `lecture-3`, `lecture-24`, ...) |
| MIT 6.0001 Intro to CS and Programming in Python (Fall 2016) | Modern recording quality; appears on the Internet Archive | CC BY-NC-SA | search "MIT 6.0001 Fall 2016" on https://archive.org |

**Suggested mix of 5 for the plan:** 3 clean English lectures (e.g. 18.06 lectures and 6.0001), 1 noisier recording (an older audio-only lecture such as 9.20, or your own phone recording of a real class), 1 podcast or meeting (see section 2).

Because the licence is NonCommercial-ShareAlike, a portfolio project is fine, but do not redistribute the audio in your repo or Space. Keep `data/audio/` git-ignored and link to the sources. Only your own annotations (chapter times, reference summaries) go in the repo.

**Downloading from the Internet Archive (no YouTube scraping needed):**

```bash
pip install internetarchive
ia list MIT18.06SCF11                       # see which files exist
ia download MIT18.06SCF11 --glob="*.mp4" --destdir=downloads/
```

**Extract mono 16 kHz audio (smaller, and what Whisper uses internally):**

```bash
ffmpeg -i downloads/lecture.mp4 -vn -ac 1 -ar 16000 data/audio/lecture01.mp3
```

## 2. Meetings and podcasts

| Dataset | Why use it | Link |
|---|---|---|
| **AMI Meeting Corpus** (100 h of meetings) | Real meeting audio. The official annotation package should include topic segmentation, which could give you free gold chapter boundaries for your meeting example. Verify this in the annotation zip before you plan around it. | Corpus: https://groups.inf.ed.ac.uk/ami/corpus/ . Hugging Face: `load_dataset("edinburghcstr/ami", "ihm")` (headset mics) or `"sdm"` (distant mic). Annotations: http://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip |
| ICSI Meeting Corpus | 75 mixed-down meeting recordings with annotations. This is a community mirror, so check the licence on the page. | https://huggingface.co/datasets/ggfox00000/dia-ICSIMeetingCorpus-all |
| Spotify Podcast Dataset (100k episodes) | Paper: https://arxiv.org/abs/2004.04270 . I could not confirm it is still downloadable, so do not plan on it unless you already have access. | n/a |

For a podcast example, the simplest legal route is a podcast that publishes under a Creative Commons licence (check the show's licence page), or your own recording.

## 3. English speech with ready-made transcripts (for the WER gate, no hand-correcting)

| Dataset | Notes | Link |
|---|---|---|
| **TED-LIUM 3** | 2,351 TED talks, 452 h, English. Dev/test talks have manual transcripts, so you can compute WER directly. Licence is CC BY-NC-ND 3.0 (fine for evaluation, do not redistribute). Also on OpenSLR (resource 51). | TFDS catalog: https://tensorflow.google.cn/datasets/catalog/tedlium |

This is a good cross-check for the "word accuracy ≥ 85%" gate because it needs no annotation from you. Your own corrected excerpts from real lectures are still the more convincing number, so report both.

## 4. Sinhala and Tamil (stretch goal)

Important caveat: these are **read-aloud sentences recorded by volunteers**, not lectures. They are good for measuring Whisper's word error rate in each language. They are not suitable for chaptering or summarisation. For a real Sinhala or Tamil lecture you need your own recording (or a lecture you have permission to use).

| Dataset | Details | Link |
|---|---|---|
| **Large Sinhala ASR (OpenSLR SLR52)** | About 185K utterances, 16 kHz FLAC recorded on phones, CC BY-SA 4.0. Contains `utt_spk_text.tsv` with transcripts. Large download, so grab only the first zip part. | https://openslr.org/52/ |
| Sinhala TTS (OpenSLR SLR30) | About 3K high-quality recordings, 48 kHz, CC BY 4.0. Smaller. | https://www.openslr.org/30/ |
| **Tamil multi-speaker (OpenSLR SLR65)** | High-quality read Tamil sentences, CC BY 4.0 | https://www.openslr.org/65/ . Hugging Face: `load_dataset("deepdml/openslr65-tamil")` or `load_dataset("ylacombe/google-tamil", "female")` |
| Mozilla Common Voice (Sinhala/Tamil) | Crowd-read speech with validated subsets. The hosting location has changed over time, so start from the official site. | https://commonvoice.mozilla.org/datasets |

**How to use them for the write-up:** take 100-200 utterances per language, run Whisper-small with `language="sinhala"` / `"tamil"`, and report WER next to your English number. Expect it to be much worse; that gap is the interesting finding. Also try whisper-medium to show whether a bigger model closes it.

## Checklist before you rely on a source

- [ ] Licence allows your use (portfolio, non-commercial)
- [ ] You are not putting the audio itself in your public repo
- [ ] Each source and licence is listed in your README's "Data" section
