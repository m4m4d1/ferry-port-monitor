from datetime import datetime, timezone

import pytest

from app import ports, simulator


def row(port="merak", car=0, truck=0, moto=0, wave=0.8, wind=10.0, minute=0, suspended=False):
    return {"port_id": port, "timestamp": f"2026-10-26T03:{minute:02d}:00+00:00", "queue_car": car,
            "queue_truck": truck, "queue_motorcycle": moto, "wave": wave, "wind": wind, "suspended": suspended}


@pytest.mark.parametrize("wave,wind,expected", [(0.6, 8, "calm"), (1.4, 8, "caution"), (0.6, 18, "caution"),
                                                (2.5, 8, "suspended"), (0.6, 26, "suspended")])
def test_weather_status(wave, wind, expected):
    assert ports.weather_status(wave, wind) == expected


def test_empty_queue_has_no_wait():
    assert ports.estimate_wait({"car": 0, "truck": 0, "motorcycle": 0}, "merak-bakauheni") == \
        {"car": 0.0, "truck": 0.0, "motorcycle": 0.0}


def test_wait_grows_with_queue_and_headway():
    headway = simulator.headway_hours("merak-bakauheni")
    one = ports.estimate_wait({"car": 30, "truck": 10, "motorcycle": 40}, "merak-bakauheni")
    assert one["car"] == pytest.approx(0.5 * headway, abs=0.01)
    big = ports.estimate_wait({"car": 30, "truck": 270, "motorcycle": 40}, "merak-bakauheni")
    assert big["truck"] > 5 * headway > big["car"]
    slow = ports.estimate_wait({"car": 30, "truck": 10, "motorcycle": 40}, "bajoe-kolaka")
    assert slow["car"] > one["car"]


def test_waiting_for_a_rare_sailing_is_not_congestion():
    small = ports.assess(row(port="bajoe", car=9, truck=9, moto=12))
    assert small["wait_hours"] > 2 and small["departures_needed"] == 1
    assert small["status"] == "normal"
    assert ports.assess(row(port="bajoe", car=60, truck=40, moto=20))["status"] == "congested"


def test_assess_status_bands():
    assert ports.assess(row(car=20, truck=10))["status"] == "normal"
    assert ports.assess(row(car=20, truck=200))["status"] in {"busy", "congested"}
    assert ports.assess(row(car=900, truck=400, moto=200))["status"] == "congested"
    held = ports.assess(row(car=20, wave=3.1))
    assert held["status"] == "suspended" and held["suspended"]


def test_alert_episodes():
    rows = [row(car=20, minute=0), row(car=1500, truck=200, minute=15, wave=2.8), row(car=1500, truck=250, minute=30, wave=2.9),
            row(car=100, minute=45)]
    hits = ports.alerts(rows)
    kinds = {a["kind"] for a in hits}
    assert kinds == {"long_queue", "long_wait", "suspended"}
    sus = next(a for a in hits if a["kind"] == "suspended")
    assert sus["wave"] == 2.9 and not sus["active"] and sus["route_id"] == "merak-bakauheni"
    queue = next(a for a in hits if a["kind"] == "long_queue")
    assert queue["vehicles"] == 1750 and queue["end"] == rows[3]["timestamp"]


def test_vessel_states():
    now = datetime(2026, 10, 26, 3, 30, tzinfo=timezone.utc)
    dep = {"from_port": "merak", "to_port": "bakauheni", "scheduled": "2026-10-26T03:00:00+00:00",
           "arrival": "2026-10-26T05:00:00+00:00", "status": "departed", "load_units": 100, "capacity": 135}
    assert ports.vessel_view("KMP X", "merak-bakauheni", dep, now)["state"] == "sailing"
    assert ports.vessel_view("KMP X", "merak-bakauheni", dep, now.replace(hour=6))["state"] == "berthed"
    assert ports.vessel_view("KMP X", "merak-bakauheni", {**dep, "status": "cancelled"}, now)["state"] == "held"
