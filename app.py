"""Gradio front-end for LectureIO (deployable as a Hugging Face Space)."""

import tempfile
from pathlib import Path

import gradio as gr

from lectureio.config import Config
from lectureio.export import cards_to_anki_csv
from lectureio.pipeline import LectureIO
from lectureio.utils import fmt_time, save_json

MAX_MIN = 20  # keep free CPU Spaces responsive
engine = LectureIO(Config(max_audio_minutes=MAX_MIN))

LANGS = ["auto-detect", "english", "sinhala", "tamil"]


def run(audio_path, language, alpha, cards_per_chapter, progress=gr.Progress()):
    if not audio_path:
        raise gr.Error("Please upload or record an audio file first.")
    engine.cfg.language = None if language == "auto-detect" else language
    engine.cfg.alpha = float(alpha)
    engine.cfg.cards_per_chapter = int(cards_per_chapter)
    try:
        result = engine.process(audio_path, progress=lambda f, d: progress(f, desc=d))
    except ValueError as e:
        raise gr.Error(str(e))

    md = []
    for ch in result["chapters"]:
        md.append(f"### {ch['id']}. [{fmt_time(ch['start'])} – {fmt_time(ch['end'])}]\n{ch['summary']}\n")
    rows = [
        [ch["id"], c["question"], c["answer"]]
        for ch in result["chapters"] for c in ch["cards"]
    ]
    out_dir = Path(tempfile.mkdtemp())
    anki = out_dir / "flashcards_anki.csv"
    cards_to_anki_csv(result["chapters"], anki)
    js = out_dir / "lectureio_result.json"
    save_json(result, js)
    transcript = "\n".join(f"[{fmt_time(s['start'])}] {s['text']}" for s in result["sentences"])
    return "\n".join(md), rows, transcript, str(anki), str(js)


with gr.Blocks(title="LectureIO") as demo:
    gr.Markdown(
        "# LectureIO\nUpload a lecture, podcast or meeting recording and get a chaptered "
        f"transcript, chapter summaries and flashcards. Recordings up to {MAX_MIN} minutes."
    )
    with gr.Row():
        with gr.Column(scale=1):
            audio = gr.Audio(type="filepath", label="Recording", sources=["upload", "microphone"])
            lang = gr.Dropdown(LANGS, value="auto-detect", label="Spoken language")
            alpha = gr.Slider(0.0, 1.5, value=0.5, step=0.05, label="Chapter threshold (lower = more chapters)")
            n_cards = gr.Slider(1, 6, value=3, step=1, label="Flashcards per chapter")
            btn = gr.Button("Generate study pack", variant="primary")
        with gr.Column(scale=2):
            chapters_md = gr.Markdown(label="Chapters")
            cards = gr.Dataframe(headers=["Chapter", "Question", "Answer"], wrap=True, label="Flashcards")
            with gr.Accordion("Full transcript", open=False):
                transcript = gr.Textbox(lines=12, show_label=False)
            with gr.Row():
                anki_file = gr.File(label="Anki CSV")
                json_file = gr.File(label="Full result (JSON)")
    btn.click(run, [audio, lang, alpha, n_cards], [chapters_md, cards, transcript, anki_file, json_file])

if __name__ == "__main__":
    demo.queue().launch()
