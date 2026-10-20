from lectureio.config import Config
from lectureio.flashcards import answer_support, filter_cards, pick_context_windows

CTX = "Mitochondria produce most of the cell's ATP through oxidative phosphorylation. They have a double membrane."


def card(q, a, ctx=CTX):
    return {"question": q, "answer": a, "context": ctx}


def test_answer_support():
    assert answer_support("Mitochondria produce ATP", CTX) == 1.0
    assert answer_support("Ribosomes build proteins", CTX) < 0.5
    assert answer_support("", CTX) == 0.0


def test_filter_keeps_good_card():
    kept = filter_cards([card("What do mitochondria produce in the cell?", "Most of the cell's ATP.")], Config())
    assert len(kept) == 1 and kept[0]["support"] >= 0.5


def test_filter_drops_bad_cards():
    cfg = Config()
    bad = [
        card("What do mitochondria produce in the cell", "Most of the cell's ATP."),        # no '?'
        card("What?", "ATP."),                                                              # too short
        card("What organelle makes proteins in the cell?", "Ribosomes assemble proteins."),  # ungrounded
        card("What do mitochondria produce in the cell?", ""),                              # empty answer
    ]
    assert filter_cards(bad, cfg) == []


def test_filter_dedupes_and_limits():
    cards = [
        card("What do mitochondria produce in the cell?", "Most of the cell's ATP."),
        card("What do mitochondria produce in the cell exactly?", "Most of the cell's ATP."),
        card("What kind of membrane do mitochondria have?", "A double membrane."),
    ]
    kept = filter_cards(cards, Config())
    assert len(kept) == 2
    assert len(filter_cards(cards, Config(), limit=1)) == 1


def test_pick_context_windows_without_embeddings():
    sents = [f"Sentence number {i} about topic." for i in range(12)]
    wins = pick_context_windows(sents, None, n=3)
    assert 1 <= len(wins) <= 3 and all(isinstance(w, str) and w for w in wins)
    assert pick_context_windows([], None, 3) == []
