"""Mock preview mode: happy path, downloads, history, and regeneration."""

from __future__ import annotations

import csv
import io
import json
import time

from .conftest import make_client, upload, wait_for_terminal


def test_full_mock_job_happy_path_and_exports(tmp_path):
    # Small non-zero delay so stage/progress transitions are visibly monotonic.
    client, settings, manager = make_client(tmp_path, mock_delay=0.02)
    with client:
        resp = upload(client, name="../evil/lecture.MP3", alpha=0.7, cards_per_chapter=4)
        assert resp.status_code == 202
        created = resp.json()
        jid = created["job_id"]
        assert created["status"] in {"queued", "running"}
        assert created["kind"] == "pipeline"
        assert created["parent_job_id"] is None
        assert created["source"]["filename"] == "lecture.MP3"
        assert created["settings"]["alpha"] == 0.7
        assert created["settings"]["cards_per_chapter"] == 4
        assert created["source"]["duration_sec"] is None or created["source"]["duration_sec"] > 0

        observed: list[tuple[float, str]] = []
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            cur = client.get(f"/api/jobs/{jid}").json()
            observed.append((cur["progress"], cur["stage"]))
            if cur["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.005)
        job = wait_for_terminal(client, jid)
        assert job["status"] == "succeeded", job.get("error")
        assert job["progress"] == 1.0
        assert job["stage"] == "complete"
        assert job["finished_at"] is not None
        assert job["error"] is None
        assert all(0.0 <= p <= 1.0 for p, _ in observed)
        assert [p for p, _ in observed] == sorted(p for p, _ in observed)
        assert "transcribing" in {s for _, s in observed}
        assert "chaptering" in {s for _, s in observed}
        assert "summarizing" in {s for _, s in observed}
        assert "generating_flashcards" in {s for _, s in observed}

        result = job["result"]
        assert result["duration_sec"] > 0
        assert len(result["transcript"]) >= 10
        assert len(result["chapters"]) == 3
        assert result["total_cards"] == sum(len(ch["cards"]) for ch in result["chapters"])
        assert result["total_cards"] == 12  # 3 chapters * 4 cards
        assert result["settings"]["cards_per_chapter"] == 4
        assert all(v.startswith("mock/") for v in result["models"].values())
        assert all(isinstance(v, (int, float)) for v in result["timings"].values())
        for ch in result["chapters"]:
            assert ch["summary"]
            assert ch["text"]
            assert ch["end"] >= ch["start"]
            assert ch["card_diagnostics"] is not None
            for idx, card in enumerate(ch["cards"], start=1):
                assert card["id"] == f"{ch['id']}-{idx}"
                assert card["chapter_id"] == ch["id"]
                assert card["question"] and card["answer"]
                assert isinstance(card["support"], (int, float))
                assert card["filter_profile"] in {"standard", "relaxed"}

        # Audio download (mock uses the original safe upload).
        audio = client.get(f"/api/jobs/{jid}/audio")
        assert audio.status_code == 200
        assert audio.content[:4] == b"RIFF"
        assert len(audio.content) > 100
        assert audio.headers["content-disposition"].startswith("attachment;")

        # Anki CSV (headerless project convention).
        csv_resp = client.get(f"/api/jobs/{jid}/export/anki.csv")
        assert csv_resp.status_code == 200
        assert "lectureio-anki.csv" in csv_resp.headers["content-disposition"]
        rows = list(csv.reader(io.StringIO(csv_resp.text)))
        assert len(rows) == result["total_cards"]
        assert all(len(row) == 3 for row in rows)
        assert "What is" in rows[0][0]

        # Raw pipeline result JSON.
        json_resp = client.get(f"/api/jobs/{jid}/export/result.json")
        assert json_resp.status_code == 200
        assert "lectureio-result.json" in json_resp.headers["content-disposition"]
        raw = json_resp.json()
        assert "sentences" in raw and "chapters" in raw and raw["mock"] is True

        # Timestamped transcript.
        txt_resp = client.get(f"/api/jobs/{jid}/export/transcript.txt")
        assert txt_resp.status_code == 200
        assert "lectureio-transcript.txt" in txt_resp.headers["content-disposition"]
        first_line = txt_resp.text.splitlines()[0]
        assert first_line.startswith("[00:00 - ")
        assert "] " in first_line

        # History/list response excludes result.
        listing = client.get("/api/jobs?limit=20").json()["jobs"]
        assert len(listing) == 1
        assert "result" not in listing[0]
        assert listing[0]["job_id"] == jid
        assert client.get("/api/jobs?limit=0").status_code == 422
        assert client.get("/api/jobs?limit=101").status_code == 422

        # Regeneration creates a child, keeps parent unchanged, updates count/profile.
        regen = client.post(
            f"/api/jobs/{jid}/flashcards/regenerate",
            json={"cards_per_chapter": 2, "filter_profile": "relaxed"},
        )
        assert regen.status_code == 202
        child_id = regen.json()["job_id"]
        assert regen.json()["kind"] == "flashcards_only"
        assert regen.json()["parent_job_id"] == jid
        assert regen.json()["settings"]["cards_per_chapter"] == 2
        child = wait_for_terminal(client, child_id)
        assert child["status"] == "succeeded", child.get("error")
        assert child["result"]["settings"]["cards_per_chapter"] == 2
        assert child["result"]["total_cards"] == 6
        assert child["result"]["transcript"] == result["transcript"]
        assert [ch["summary"] for ch in child["result"]["chapters"]] == [
            ch["summary"] for ch in result["chapters"]
        ]
        assert all(
            card["filter_profile"] == "relaxed"
            for ch in child["result"]["chapters"]
            for card in ch["cards"]
        )
        assert client.get(f"/api/jobs/{child_id}/audio").status_code == 200
        assert len(list(csv.reader(io.StringIO(client.get(f"/api/jobs/{child_id}/export/anki.csv").text)))) == 6
        assert client.get(f"/api/jobs/{child_id}/export/result.json").status_code == 200
        assert client.get(f"/api/jobs/{child_id}/export/transcript.txt").status_code == 200
        parent_now = client.get(f"/api/jobs/{jid}").json()
        assert parent_now["result"]["total_cards"] == 12
        assert parent_now["result"]["settings"]["cards_per_chapter"] == 4
        assert all(
            card["filter_profile"] == "standard"
            for ch in parent_now["result"]["chapters"]
            for card in ch["cards"]
        )
        assert manager.mock_mode is True


def test_regeneration_rejects_non_succeeded_parent(tmp_path):
    client, _, manager = make_client(tmp_path, mock_delay=0.5)
    with client:
        resp = upload(client)
        jid = resp.json()["job_id"]
        manager._events[jid].set()
        assert client.post(f"/api/jobs/{jid}/flashcards/regenerate", json={}).status_code == 409
        manager.cancel(jid)
        assert wait_for_terminal(client, jid)["status"] == "cancelled"
        assert client.post(f"/api/jobs/{jid}/flashcards/regenerate", json={}).status_code == 409


def test_queued_and_running_cancellation(tmp_path):
    client, _, manager = make_client(tmp_path, mock_delay=0.4, max_workers=1)
    with client:
        first = upload(client).json()["job_id"]
        second = upload(client).json()["job_id"]
        # Cancel the queued job immediately.
        cancelled = client.post(f"/api/jobs/{second}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        assert cancelled.json()["finished_at"] is not None
        # Wait until the first job is actually running, then request cancellation.
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            cur = client.get(f"/api/jobs/{first}").json()
            if cur["status"] == "running":
                break
            time.sleep(0.005)
        req = client.post(f"/api/jobs/{first}/cancel").json()
        assert req["status"] == "running"
        assert "Cancellation requested" in req["message"]
        done = wait_for_terminal(client, first, timeout=3.0)
        assert done["status"] == "cancelled"
        assert done["error"] is None
        assert wait_for_terminal(client, second)["status"] == "cancelled"
