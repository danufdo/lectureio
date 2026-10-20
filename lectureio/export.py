import csv
from pathlib import Path


def cards_to_anki_csv(chapters: list[dict], path: str | Path, deck_tag: str = "LectureIO") -> int:
    """Write an Anki-importable CSV (Front, Back, Tags; no header). Returns the number of cards."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for ch in chapters:
            for card in ch.get("cards", []):
                writer.writerow([card["question"], card["answer"], f"{deck_tag} chapter_{ch['id']}"])
                n += 1
    return n
