"""Tests for the local FastAPI + HTMX dashboard (no network, no real commands)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from scrapling_studio.web import app as web_app


@pytest.fixture()
def client(tmp_path):
    run = tmp_path / "output_v2"
    run.mkdir()
    Image.new("RGB", (320, 300), (24, 36, 60)).save(run / "board_demo_v2.png")
    Image.new("RGB", (320, 200), (60, 24, 36)).save(run / "timeline_chart.png")
    (run / "demo_highlights.json").write_text(json.dumps({"prefix": "demo"}), encoding="utf-8")
    application = web_app.create_app([run], cwd=tmp_path)
    with TestClient(application) as test_client:
        yield test_client, run


def test_healthz(client):
    test_client, _ = client
    response = test_client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_index_lists_run(client):
    test_client, _ = client
    response = test_client.get("/")
    assert response.status_code == 200
    assert "board_demo_v2.png" in response.text
    assert "output_v2" in response.text


def test_api_runs(client):
    test_client, _ = client
    payload = test_client.get("/api/runs").json()
    assert payload["version"]
    assert len(payload["runs"]) == 1
    assert payload["runs"][0]["boards"] == 1
    assert payload["runs"][0]["charts"] == 1


def test_run_detail(client):
    test_client, _ = client
    run_id = test_client.get("/api/runs").json()["runs"][0]["id"]
    response = test_client.get(f"/runs/{run_id}")
    assert response.status_code == 200
    assert "board_demo_v2.png" in response.text
    assert "demo_highlights.json" in response.text


def test_thumbnail_and_full_media(client):
    test_client, _ = client
    run_id = test_client.get("/api/runs").json()["runs"][0]["id"]
    thumb = test_client.get(f"/media/{run_id}/board_demo_v2.png?w=120")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"
    assert thumb.content[:2] == b"\xff\xd8"
    full = test_client.get(f"/media/{run_id}/board_demo_v2.png")
    assert full.status_code == 200
    assert full.headers["content-type"] == "image/png"


def test_path_traversal_is_rejected(client):
    test_client, run = client
    (run.parent / "secret.txt").write_text("nope", encoding="utf-8")
    run_id = test_client.get("/api/runs").json()["runs"][0]["id"]
    for name in ("%2E%2E%2Fsecret.txt", "..%2Fsecret.txt", "%2E%2E%5Csecret.txt"):
        response = test_client.get(f"/media/{run_id}/{name}")
        assert response.status_code == 404, name
    assert test_client.get("/runs/does-not-exist").status_code == 404


def test_report_served(client):
    test_client, _ = client
    run_id = test_client.get("/api/runs").json()["runs"][0]["id"]
    response = test_client.get(f"/reports/{run_id}/demo_highlights.json")
    assert response.status_code == 200
    assert response.json()["prefix"] == "demo"


def test_doctor_pages(client):
    test_client, _ = client
    page = test_client.get("/doctor")
    assert page.status_code == 200
    assert "Doctor" in page.text
    partial = test_client.post("/doctor/run")
    assert partial.status_code == 200
    assert "kaggle-token" in partial.text


def test_actions_are_fixed_commands(client, monkeypatch):
    test_client, _ = client
    calls = []

    def fake_run(command, *, timeout=180, cwd=None):
        calls.append(command)
        return {"ok": True, "code": 0, "output": f"ran {command[-1]}"}

    monkeypatch.setattr(web_app, "_run_command", fake_run)
    response = test_client.post("/actions/verify")
    assert response.status_code == 200
    assert "Validation suite" in response.text
    response = test_client.post("/actions/dry-run")
    assert response.status_code == 200
    assert "Clipper dry-run" in response.text
    assert calls and calls[0][-1].endswith("verify_suite.py")
    assert any(part.endswith("local_clipper.py") for part in calls[1])
