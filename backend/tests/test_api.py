from __future__ import annotations

import io
import json
import time

import docx
import pytest
from fastapi.testclient import TestClient

from app.case_store import CaseStore
from app.main import create_app
from app.storage import RunStore

from .fakes import FakeLLM, ScriptedTurn


@pytest.fixture
def client(tmp_path):
    llm = FakeLLM(script=[ScriptedTurn("Offer.", action="propose_final_deal", terms="T"), ScriptedTurn("Deal.", action="accept_deal")])
    app = create_app(llm_factory=lambda: llm, store=RunStore(tmp_path), case_store=CaseStore(tmp_path))
    with TestClient(app) as c:
        yield c


def _setup_payload():
    return {
        "roles": {"a": {"name": "FWB"}, "b": {"name": "Camp Commander"}},
        "role_of_interest": "a",
        "opening_role": "a",
        "max_rounds": 3,
        "documents": [{"id": "1", "filename": "n.txt", "text": "news", "visibility": "shared"}],
    }


def _wait_complete(client, run_id):
    for _ in range(200):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("complete", "error"):
            return run
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def test_case_upload_extracts_docx_and_cleans_names(client):
    document = docx.Document()
    document.add_paragraph("Hello from a docx")
    buf = io.BytesIO()
    document.save(buf)
    response = client.post(
        "/api/cases",
        files=[
            ("files", ("Folder/Copy of brief.docx", buf.getvalue(), "application/octet-stream")),
            ("files", ("notes.txt", b"plain notes", "text/plain")),
        ],
    )
    assert response.status_code == 201
    docs = response.json()["documents"]
    assert [d["filename"] for d in docs] == ["brief.docx", "notes.txt"]
    assert docs[0]["text"] == "Hello from a docx"


def test_case_upload_rejects_only_unknown_types(client):
    response = client.post("/api/cases", files=[("files", ("x.png", b"123", "image/png"))])
    assert response.status_code == 400


def test_setup_validation(client):
    payload = _setup_payload()
    payload["roles"] = {"a": {"name": "FWB"}}
    assert client.post("/api/runs", json=payload).status_code == 422


def test_run_lifecycle_and_sse(client):
    created = client.post("/api/runs", json=_setup_payload())
    assert created.status_code == 201
    run_id = created.json()["id"]

    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events") as stream:
        for line in stream.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
                if events[-1]["type"] == "done":
                    break
    types = [e["type"] for e in events]
    assert types[0] == "round_start"
    assert "token" in types and "message_end" in types and "round_cost" in types
    assert "analysis" in types and types[-1] == "done"
    assert [e["id"] for e in events] == list(range(len(events)))

    run = _wait_complete(client, run_id)
    assert run["end_reason"] == "agreement"
    assert run["cost_summary"]["total_usd"] > 0

    # Reconnect with Last-Event-ID replays only newer events.
    with client.stream("GET", f"/api/runs/{run_id}/events", headers={"Last-Event-ID": str(len(events) - 3)}) as stream:
        replayed = [json.loads(l[6:]) for l in stream.iter_lines() if l.startswith("data: ")]
    assert [e["id"] for e in replayed] == [len(events) - 2, len(events) - 1]

    listing = client.get("/api/runs").json()
    assert listing[0]["id"] == run_id and listing[0]["total_usd"] > 0

    assert client.post(f"/api/runs/{run_id}/pause").status_code == 409
    assert client.delete(f"/api/runs/{run_id}").status_code == 204
    assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_unknown_run(client):
    assert client.get("/api/runs/deadbeef").status_code == 404
    assert client.get("/api/runs/deadbeef/events").status_code == 404
