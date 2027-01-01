"""Static SPA serving, API 404 isolation, and path traversal protection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from lectureio.api import create_app

from .conftest import make_settings


def test_spa_fallback_assets_and_api_404(tmp_path):
    dist = tmp_path / "frontend_dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>LectureIO SPA</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP_SECRET", encoding="utf-8")

    settings = make_settings(tmp_path, frontend_dist=dist)
    app = create_app(server_settings=settings)
    client = TestClient(app)
    assert client.get("/").text == "<html><body>LectureIO SPA</body></html>"
    assert client.get("/jobs/123").text == "<html><body>LectureIO SPA</body></html>"
    assert client.get("/assets/app.js").text == "console.log('ok');"

    missing = client.get("/api/does-not-exist")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/json")
    assert "detail" in missing.json()
    assert "LectureIO SPA" not in missing.text
    assert client.post("/api/does-not-exist").status_code == 404

    traversal = client.get("/%2e%2e/secret.txt")
    assert traversal.status_code == 404
    assert "TOP_SECRET" not in traversal.text


def test_no_frontend_dist_returns_json_404(tmp_path):
    settings = make_settings(tmp_path, frontend_dist=tmp_path / "missing_dist")
    client = TestClient(create_app(server_settings=settings))
    resp = client.get("/")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("application/json")
    assert "detail" in resp.json()
