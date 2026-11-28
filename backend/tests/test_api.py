"""API endpoints, run against the in-memory JSON repository (no database)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_repo


@pytest.fixture
def client(repo):
    app.dependency_overrides[get_repo] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_list_and_get_clients(client):
    clients = client.get("/clients").json()
    assert len(clients) == 15 and all(c["summary"] for c in clients)
    detail = client.get("/clients/C-05").json()
    assert detail["profile"]["name"] == "Hannah L."
    assert detail["feedback"] and detail["call_summaries"]
    assert client.get("/clients/C-99").status_code == 404


def test_recommendations_shape(client):
    body = client.get("/clients/C-01/recommendations").json()
    first = body["recommendations"][0]
    assert {"low", "mid", "high"} == set(first["numbers"]["coc"])
    assert first["numbers"]["cash_needed"] > 0 and first["explanation"]
    assert all(e["rules"] for e in body["excluded"])


def test_new_feedback_changes_the_next_recommendations(client):
    before = client.get("/clients/C-08/recommendations").json()
    top = before["recommendations"][0]["deal_id"]
    r = client.post("/feedback", json={"client_id": "C-08", "deal_id": top, "reaction": "down",
                                       "comment": "Too close to the neighbors"})
    assert r.status_code == 201
    after = client.get("/clients/C-08/recommendations").json()
    assert top not in [x["deal_id"] for x in after["recommendations"]]
    assert any(e["deal_id"] == top and e["rules"][-1]["rule"] == "client_passed" for e in after["excluded"])
    assert any(s["kind"] == "prefer_privacy" for s in after["signals"])


def test_feedback_validation(client):
    assert client.post("/feedback", json={"client_id": "C-01", "deal_id": "D-101", "reaction": "meh"}).status_code == 422
    assert client.post("/feedback", json={"client_id": "C-01", "deal_id": "D-999", "reaction": "up"}).status_code == 404
