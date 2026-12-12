from fastapi.testclient import TestClient

from app.main import app

GOOD = {"port_id": "ketapang", "queue_car": 40, "queue_truck": 25, "queue_motorcycle": 90, "wave": 0.7, "wind": 9}


def test_ingest_stores_and_assesses_an_observation():
    with TestClient(app) as c:
        res = c.post("/api/observations", json=GOOD)
        assert res.status_code == 201
        body = res.json()
        assert body["vehicles"] == 155 and body["status"] in {"normal", "busy"}
        assert not body["suspended"]
        latest = c.get("/api/ports/ketapang").json()["latest"]
        assert latest["queue_truck"] == 25 and latest["source"] == "api"


def test_high_waves_suspend_sailing_and_raise_an_alert():
    with TestClient(app) as c:
        body = c.post("/api/observations", json={**GOOD, "port_id": "padangbai", "wave": 3.2}).json()
        assert body["suspended"] and body["status"] == "suspended"
        alerts = c.get("/api/alerts").json()
        assert any(a["kind"] == "suspended" and a["route_id"] == "padangbai-lembar" and a["active"] for a in alerts)
        assert c.get("/api/summary").json()["routes_suspended"] == 1


def test_harbourmaster_decision_overrides_the_weather_rule():
    with TestClient(app) as c:
        body = c.post("/api/observations", json={**GOOD, "wave": 1.0, "suspended": True}).json()
        assert body["status"] == "suspended"


def test_long_queue_is_congested():
    with TestClient(app) as c:
        body = c.post("/api/observations", json={**GOOD, "queue_car": 500, "queue_truck": 300, "queue_motorcycle": 400}).json()
        assert body["status"] == "congested" and body["wait_hours"] >= 3
        kinds = {a["kind"] for a in c.get("/api/alerts").json()}
        assert {"long_queue", "long_wait"} <= kinds


def test_ingest_validates_input():
    with TestClient(app) as c:
        assert c.post("/api/observations", json={**GOOD, "port_id": "atlantis"}).status_code == 422
        assert c.post("/api/observations", json={**GOOD, "queue_car": -1}).status_code == 422
        assert c.post("/api/observations", json={**GOOD, "wave": 40}).status_code == 422
        assert c.post("/api/observations", json={"port_id": "merak"}).status_code == 422


def test_api_key_is_enforced_when_set(monkeypatch):
    monkeypatch.setenv("FP_API_KEY", "secret")
    with TestClient(app) as c:
        assert c.post("/api/observations", json=GOOD).status_code == 401
        assert c.post("/api/observations", json=GOOD, headers={"X-API-Key": "secret"}).status_code == 201
