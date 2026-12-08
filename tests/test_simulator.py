from datetime import datetime, timedelta, timezone

import pytest

from app import db, simulator
from app.config import CATEGORIES, PORTS, ROUTES

START = datetime(2026, 10, 19, tzinfo=timezone.utc)


def test_snapshots_every_15_minutes_for_every_port():
    result = simulator.Sim(START, 1).run(START + timedelta(hours=6))
    assert len(result["status"]) == 24 * len(PORTS)
    for r in result["status"]:
        assert min(r["queue_car"], r["queue_truck"], r["queue_motorcycle"]) >= 0
        assert 0 < r["wave"] < 6 and 0 <= r["wind"] < 45


def test_timetable_matches_fleet_size():
    route = "merak-bakauheni"
    deps = simulator.departures_between(route, START, START + timedelta(hours=24))
    per_direction = 24 / simulator.headway_hours(route)
    assert abs(len(deps) - 2 * per_direction) <= 2
    assert {d["from_port"] for d in deps} == set(ROUTES[route]["ports"])
    for d in deps:
        assert d["arrival"] - d["scheduled"] == timedelta(hours=ROUTES[route]["crossing"])


def test_loading_respects_deck_capacity_and_queue():
    queue = {"car": 200.0, "truck": 200.0, "motorcycle": 200.0}
    take = simulator.load(queue, 135)
    units = sum(n * CATEGORIES[c]["units"] for c, n in take.items())
    assert units <= 135 and units > 130
    assert take["truck"] == 27  # half the deck: 67.5 units / 2.5
    small = simulator.load({"car": 3.0, "truck": 1.0, "motorcycle": 4.0}, 135)
    assert small == {"car": 3, "truck": 1, "motorcycle": 4}


def test_storms_suspend_sailing():
    assert simulator.suspended(2.6, 10) and simulator.suspended(1.0, 30)
    assert not simulator.suspended(1.0, 12)
    result = simulator.Sim(START, 2).run(START + timedelta(days=10), snapshot_minutes=60)
    held = [d for d in result["departures"] if d["status"] == "cancelled"]
    assert held and all(d["load_units"] == 0 for d in held)
    sailed = [d for d in result["departures"] if d["status"] == "departed"]
    assert all(d["load_units"] <= d["capacity"] for d in sailed)


def test_holiday_peak_multiplies_arrivals():
    lebaran = datetime(2027, 3, 8, tzinfo=timezone.utc)  # a Monday in the Lebaran window, like START
    assert simulator.arrival_rate("merak", "car", lebaran) == pytest.approx(2.8 * simulator.arrival_rate("merak", "car", START))
    assert simulator.arrival_rate("merak", "truck", lebaran) == pytest.approx(0.4 * simulator.arrival_rate("merak", "truck", START))


def test_weather_is_deterministic():
    t = START + timedelta(hours=5)
    assert simulator.weather("padangbai-lembar", t) == simulator.weather("padangbai-lembar", t)


def test_backfill_and_restore():
    n = simulator.backfill(hours=6)
    assert n == 24 * len(PORTS)
    assert db.count() == n
    assert set(db.latest_by_port()) == set(PORTS)
    assert db.departures(hours=6)
    sim = simulator.Sim.restore(seed=1)
    assert set(sim.queues) == set(PORTS)
