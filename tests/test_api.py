from fastapi.testclient import TestClient

from app import simulator
from app.config import PORTS, ROUTES
from app.main import app


def client() -> TestClient:
    simulator.backfill(hours=24)
    return TestClient(app)


def test_health():
    with client() as c:
        body = c.get("/api/health").json()
        assert body["status"] == "ok" and body["snapshots"] == 96 * len(PORTS)


def test_ports_have_queues_waits_and_status():
    with client() as c:
        items = c.get("/api/ports").json()
        assert len(items) == len(PORTS)
        for p in items:
            assert p["latest"]["status"] in {"normal", "busy", "congested", "suspended"}
            assert p["latest"]["vehicles"] >= 0 and p["latest"]["wait_hours"] >= 0
            assert set(p["latest"]["waits"]) == {"car", "truck", "motorcycle"}


def test_port_detail_history_and_unknown_port():
    with client() as c:
        body = c.get("/api/ports/merak").json()
        assert body["destination"]["id"] == "bakauheni"
        assert body["next_departures"] and all(d["from_port"] == "merak" for d in body["next_departures"])
        assert body["recent_departures"]
        hist = c.get("/api/ports/merak/history?hours=12").json()
        assert 47 <= len(hist) <= 49
        assert c.get("/api/ports/atlantis").status_code == 404


def test_routes_and_departures():
    with client() as c:
        routes = c.get("/api/routes").json()
        assert [r["id"] for r in routes] == list(ROUTES)
        for r in routes:
            assert r["weather"] in {"calm", "caution", "suspended"}
            assert len(r["vessels"]) == len(ROUTES[r["id"]]["vessels"])
            assert r["departed"] + r["cancelled"] > 0
        deps = c.get("/api/departures?hours=6").json()
        assert deps["recent"] and deps["upcoming"]
        assert all(0 <= d["load_factor"] <= 100 for d in deps["recent"])


def test_summary_and_alerts():
    with client() as c:
        body = c.get("/api/summary").json()
        assert body["reporting"] == len(PORTS)
        assert body["departures_24h"] > 150
        assert 0 < body["load_factor_24h"] <= 100
        assert body["peak"]["multiplier"] >= 1
        alerts = c.get("/api/alerts?hours=24").json()
        assert len(alerts) == body["alerts_24h"]
        assert all(a["kind"] in {"long_queue", "long_wait", "suspended"} for a in alerts)
