"""REST API (and, once the web/ folder exists, the dashboard).

    uvicorn app.main:app --reload      # then open http://localhost:8000 and /docs

Environment variables:
    FP_DB                SQLite file (default data/ferry.db)
    FP_SIMULATE          1 (default) to run the crossing simulator, advanced every FP_SIM_INTERVAL seconds
    FP_SIM_INTERVAL      seconds between simulator updates (default 60)
    FP_API_KEY           if set, POST /api/observations requires the header X-API-Key
    FP_WAVE_LIMIT, FP_WIND_LIMIT, FP_WAIT_ALERT_HOURS, FP_PEAK_MULTIPLIER   see app/config.py
"""
import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from . import __version__, config, db, ports, simulator
from .config import CATEGORIES, PORT_IDS, PORTS, ROUTES
from .models import ObservationIn

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


async def simulate_forever(sim: simulator.Sim, interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        simulator.store(sim.run(datetime.now(timezone.utc)))


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    task = None
    if os.environ.get("FP_SIMULATE", "1") == "1":
        sim = simulator.start_sim(hours=72)[0] if db.count() == 0 else simulator.Sim.restore()
        task = asyncio.create_task(simulate_forever(sim, int(os.environ.get("FP_SIM_INTERVAL", "60"))))
    yield
    if task:
        task.cancel()


app = FastAPI(
    title="Ferry & Port Queue Monitor",
    description="Indonesian ferry crossings: departures, vehicle queues, estimated waiting times and weather holds.",
    version=__version__,
    lifespan=lifespan,
)


def now() -> datetime:
    return datetime.now(timezone.utc)


def check_port(port_id: str) -> None:
    if port_id not in PORT_IDS:
        raise HTTPException(404, f"unknown port '{port_id}'")


def upcoming(port_id: str | None = None, hours: float = 3) -> list[dict]:
    """Timetabled departures in the next `hours`, marked 'at risk' while the crossing is on hold."""
    latest = db.latest_by_port()
    out = []
    for route_id, r in ROUTES.items():
        row = latest.get(r["ports"][0], {})
        hold = ports.weather_status(row.get("wave"), row.get("wind"), bool(row.get("suspended"))) == "suspended"
        for d in simulator.departures_between(route_id, now(), now() + timedelta(hours=hours)):
            if port_id and d["from_port"] != port_id:
                continue
            out.append(ports.departure_view({**d, "scheduled": db.to_iso(d["scheduled"]), "arrival": db.to_iso(d["arrival"]),
                                             "status": "at_risk" if hold else "scheduled", "capacity": r["capacity"],
                                             "load_units": None}))
    return sorted(out, key=lambda d: d["scheduled"])


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "snapshots": db.count()}


@app.get("/api/meta")
def meta() -> dict:
    """Ports, crossings, vehicle categories, thresholds, peak periods and colour bands."""
    return {"ports": PORTS, "routes": {k: {kk: vv for kk, vv in r.items() if kk != "demand"} for k, r in ROUTES.items()},
            "categories": CATEGORIES, "port_bands": config.PORT_BANDS, "weather_bands": config.WEATHER_BANDS,
            "thresholds": {"wave_limit": config.WAVE_LIMIT, "wind_limit": config.WIND_LIMIT,
                           "wave_caution": config.WAVE_CAUTION, "wind_caution": config.WIND_CAUTION,
                           "wait_alert_hours": config.WAIT_ALERT_HOURS},
            "peak_periods": config.PEAK_PERIODS, "peak_now": config.peak_at(now())}


@app.get("/api/ports")
def port_list() -> list[dict]:
    latest = db.latest_by_port()
    nxt = upcoming(hours=6)
    return [ports.port_view(p, latest.get(p), [d for d in nxt if d["from_port"] == p][:1]) for p in PORTS]


@app.get("/api/ports/{port_id}")
def port(port_id: str) -> dict:
    """One port with its latest queue, the next departures and the last 12 hours of departures."""
    check_port(port_id)
    view = ports.port_view(port_id, db.latest_by_port().get(port_id), upcoming(port_id, 6)[:6])
    view["recent_departures"] = [ports.departure_view(d) for d in db.departures(12, port_id) if d["from_port"] == port_id]
    return view


@app.get("/api/ports/{port_id}/history")
def port_history(port_id: str, hours: float = Query(72, gt=0, le=24 * 30)) -> list[dict]:
    check_port(port_id)
    return [ports.assess(r) for r in db.history(port_id, hours)]


@app.get("/api/routes")
def routes(hours: float = Query(24, gt=0, le=24 * 30)) -> list[dict]:
    """Every crossing with its weather, departures and load factor over `hours`, and its vessels."""
    latest, deps, vessels = db.latest_by_port(), db.departures(hours), db.last_departure_by_vessel()
    return [ports.route_view(r, latest, deps, vessels, now()) for r in ROUTES]


@app.get("/api/departures")
def departures(hours: float = Query(12, gt=0, le=24 * 7), port: str | None = None,
               upcoming_hours: float = Query(3, ge=0, le=24)) -> dict:
    """Departures of the last `hours` (newest first) and the timetable for the next `upcoming_hours`."""
    if port:
        check_port(port)
    past = [ports.departure_view(d) for d in db.departures(hours) if not port or d["from_port"] == port]
    return {"recent": past, "upcoming": upcoming(port, upcoming_hours)}


@app.get("/api/summary")
def summary() -> dict:
    latest = [ports.assess(r) for r in db.latest_by_port().values()]
    deps = db.departures(24)
    sailed = [d for d in deps if d["status"] == "departed"]
    worst = max(latest, key=lambda r: r["wait_hours"], default=None)
    found = ports.alerts(db.history(hours=24))
    held_routes = {r: any(x["suspended"] for x in latest if x["port_id"] in ROUTES[r]["ports"]) for r in ROUTES}
    return {
        "ports": len(PORTS),
        "reporting": len(latest),
        "vehicles_queued": sum(r["vehicles"] for r in latest),
        "queued_by_category": {c: sum(r[f"queue_{c}"] for r in latest) for c in CATEGORIES},
        "longest_wait": {"port_id": worst["port_id"], "hours": worst["wait_hours"]} if worst else None,
        "status_counts": {k: sum(1 for r in latest if r["status"] == k) for k in config.PORT_BANDS},
        "departures_24h": len(sailed),
        "cancelled_24h": len(deps) - len(sailed),
        "vehicles_carried_24h": sum(d["load_car"] + d["load_truck"] + d["load_motorcycle"] for d in sailed),
        "load_factor_24h": round(100 * sum(d["load_units"] for d in sailed) / sum(d["capacity"] for d in sailed), 1)
        if sailed else None,
        "routes_suspended": sum(held_routes.values()),
        "routes": len(ROUTES),
        "peak": config.peak_at(now()),
        "alerts_active": sum(1 for a in found if a["active"]),
        "alerts_24h": len(found),
    }


@app.get("/api/alerts")
def alerts(hours: float = Query(24, gt=0, le=24 * 30)) -> list[dict]:
    return ports.alerts(db.history(hours=hours))[:200]


@app.post("/api/observations", status_code=201)
def ingest(obs: ObservationIn, x_api_key: str | None = Header(None)) -> dict:
    """Store queue counts (and weather, if known) observed at a port; returns the assessed status."""
    key = os.environ.get("FP_API_KEY")
    if key and x_api_key != key:
        raise HTTPException(401, "invalid or missing X-API-Key")
    row = obs.model_dump()
    row["timestamp"] = row["timestamp"] or now()
    row["suspended"] = bool(row["suspended"]) if row["suspended"] is not None else simulator.suspended(row["wave"], row["wind"])
    row["source"] = "api"
    db.insert_status([row])
    return ports.assess({**row, "timestamp": db.to_iso(row["timestamp"])})


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
