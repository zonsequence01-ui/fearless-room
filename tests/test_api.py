from fastapi.testclient import TestClient

from fearless.api.app import app

client = TestClient(app)


def test_status():
    r = client.get("/api/status")
    assert r.status_code == 200
    assert r.json()["mode"] in ("grid", "demo")


def test_index():
    assert client.get("/").status_code == 200
