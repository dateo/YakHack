"""Standalone mode: the API serves the built web app on its own port (runner/web_ui.py)."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from runner.web_ui import WebUi, web_dist, with_web_ui


def build(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=root></div>")
    (dist / "assets" / "app-1234.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("outside the build")
    return dist


def api():
    app = FastAPI()

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/podcasts")
    def podcasts():
        return {"podcasts": []}

    return app


def test_api_under_api_and_unchanged_for_json_clients(tmp_path):
    client = TestClient(WebUi(api(), build(tmp_path)))
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/podcasts").json() == {"podcasts": []}
    assert client.get("/health").json() == {"status": "ok"}  # scripts and the e2e tests
    assert client.get("/podcasts", headers={"Accept": "application/json"}).json() == {"podcasts": []}
    assert "swagger" in client.get("/docs", headers={"Accept": "text/html"}).text.lower()  # the API's page, not the app


def test_page_loads_get_the_app_and_files_come_from_the_build(tmp_path):
    client = TestClient(WebUi(api(), build(tmp_path)))
    page = client.get("/analysis/p123", headers={"Accept": "text/html,application/xhtml+xml"})
    assert page.status_code == 200 and "id=root" in page.text and page.headers["cache-control"] == "no-cache"
    assert client.get("/podcasts", headers={"Accept": "text/html"}).text.startswith("<!doctype html>")
    script = client.get("/assets/app-1234.js")
    assert script.text == "console.log(1)" and "javascript" in script.headers["content-type"]
    assert "immutable" in script.headers["cache-control"]
    assert client.get("/../secret.txt").status_code == 404
    assert client.get("/assets/../../secret.txt").status_code == 404


def test_without_a_build_or_switched_off_the_api_runs_alone(tmp_path):
    app = api()
    assert web_dist({"YAKHACK_WEB_DIST": str(tmp_path / "missing")}) is None
    assert with_web_ui(app, {"YAKHACK_WEB_DIST": str(tmp_path / "missing")}) is app
    dist = build(tmp_path)
    assert web_dist({"YAKHACK_WEB_DIST": str(dist)}) == dist
    assert with_web_ui(app, {"YAKHACK_WEB_DIST": str(dist), "YAKHACK_SERVE_WEB": "off"}) is app
