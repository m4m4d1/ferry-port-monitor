"""Waiting times, port and route status, and alerts.

Estimated waiting time: the queue at a port is loaded onto the coming departures, one after the
other, with the same deck rules as the vessels use (each category's share of the deck first, then
leftover space), assuming no new arrivals. If the last vehicle of a category boards on the k-th
departure, the expected wait for that category is (k - 0.5) x headway: on average half a headway
until the first departure, then one headway per extra departure. While sailing is suspended the
estimate is how long the queue needs once ferries sail again, and the port is flagged.

Waiting for the next departure is normal: where ferries sail only every few hours (Bajoe-Kolaka)
everyone waits a while. So a port only counts as busy or congested when the queue is longer than
the next departure can take ("left behind"). Port status: suspended (weather hold on its crossing),
congested (vehicles left behind with a wait of FP_WAIT_ALERT_HOURS or more, or more vehicles than
the port's `long_queue`), busy (vehicles left behind with a wait of an hour or more) or normal.
Alerts are episodes with a start and an end, found in the stored snapshots.
"""
from datetime import datetime

from .config import (BUSY_WAIT_HOURS, CATEGORIES, PORT_BANDS, PORTS, ROUTE_OF_PORT, ROUTES, WAIT_ALERT_HOURS,
                     WAVE_CAUTION, WAVE_LIMIT, WEATHER_BANDS, WIND_CAUTION, WIND_LIMIT)
from .simulator import headway_hours, load

MAX_DEPARTURES = 500


def ts(value) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def weather_status(wave: float | None, wind: float | None, suspended: bool = False) -> str:
    if suspended or (wave or 0) >= WAVE_LIMIT or (wind or 0) >= WIND_LIMIT:
        return "suspended"
    if (wave or 0) >= WAVE_CAUTION or (wind or 0) >= WIND_CAUTION:
        return "caution"
    return "calm"


def queue_of(row: dict) -> dict[str, int]:
    return {c: int(row[f"queue_{c}"]) for c in CATEGORIES}


def estimate_wait(queue: dict[str, float], route_id: str) -> dict[str, float]:
    """Expected wait in hours per category for the vehicles now in the queue."""
    route = ROUTES[route_id]
    left = {c: float(n) for c, n in queue.items()}
    cleared = {c: 0 for c in CATEGORIES if left[c] <= 0}
    k = 0
    while len(cleared) < len(CATEGORIES) and k < MAX_DEPARTURES:
        k += 1
        for c, n in load(left, route["capacity"]).items():
            left[c] -= n
        for c in CATEGORIES:
            if c not in cleared and left[c] < 1:
                cleared[c] = k
    headway = headway_hours(route_id)
    return {c: round(max(0.0, (cleared.get(c, MAX_DEPARTURES) - 0.5) * headway), 2) if cleared.get(c, 1) else 0.0
            for c in CATEGORIES}


def departures_needed(wait_hours: float, route_id: str) -> int:
    """How many departures it takes to clear a queue with this estimated wait (0 if empty)."""
    return round(wait_hours / headway_hours(route_id) + 0.5) if wait_hours > 0 else 0


def status_of(port_id: str, vehicles: int, wait: float, suspended: bool, left_behind: bool = True) -> str:
    if suspended:
        return "suspended"
    if (left_behind and wait >= WAIT_ALERT_HOURS) or vehicles >= PORTS[port_id]["long_queue"]:
        return "congested"
    return "busy" if left_behind and wait >= BUSY_WAIT_HOURS else "normal"


def assess(row: dict) -> dict:
    """A port snapshot with queue totals, waiting times and status."""
    port_id = row["port_id"]
    route_id = ROUTE_OF_PORT[port_id]
    queue = queue_of(row)
    waits = estimate_wait(queue, route_id)
    wait = max(waits.values())
    vehicles = sum(queue.values())
    hold = weather_status(row.get("wave"), row.get("wind"), bool(row.get("suspended"))) == "suspended"
    needed = departures_needed(wait, route_id)
    status = status_of(port_id, vehicles, wait, hold, needed > 1)
    return {**row, "suspended": hold, "vehicles": vehicles,
            "units": round(sum(n * CATEGORIES[c]["units"] for c, n in queue.items()), 1),
            "wait_hours": wait, "waits": waits, "departures_needed": needed, "status": status,
            "status_label": {"en": PORT_BANDS[status]["en"], "id": PORT_BANDS[status]["id"]}}


def port_view(port_id: str, latest: dict | None, upcoming: list[dict] | None = None) -> dict:
    route_id = ROUTE_OF_PORT[port_id]
    route = ROUTES[route_id]
    other = next(p for p in route["ports"] if p != port_id)
    return {
        "id": port_id, **PORTS[port_id], "route_id": route_id, "strait": route["strait"],
        "destination": {"id": other, "name": PORTS[other]["name"]},
        "headway_minutes": round(headway_hours(route_id) * 60), "crossing_hours": route["crossing"],
        "latest": assess(latest) if latest else None,
        "next_departures": upcoming or [],
    }


def departure_view(d: dict) -> dict:
    status = d.get("status", "scheduled")
    return {**d, "from_name": PORTS[d["from_port"]]["name"], "to_name": PORTS[d["to_port"]]["name"],
            "load_factor": round(100 * d["load_units"] / d["capacity"], 1) if d.get("load_units") is not None else None,
            "status": status}


def vessel_view(vessel: str, route_id: str, last: dict | None, now: datetime) -> dict:
    out = {"name": vessel, "route_id": route_id}
    if not last:
        return {**out, "state": "unknown", "at": None}
    if last["status"] == "cancelled":
        return {**out, "state": "held", "at": last["from_port"], "since": last["scheduled"]}
    if now < ts(last["arrival"]):
        return {**out, "state": "sailing", "from": last["from_port"], "to": last["to_port"], "eta": last["arrival"],
                "load_factor": round(100 * last["load_units"] / last["capacity"], 1)}
    return {**out, "state": "berthed", "at": last["to_port"], "since": last["arrival"]}


def route_view(route_id: str, latest: dict[str, dict], departures: list[dict], vessels: dict[str, dict],
               now: datetime) -> dict:
    """A crossing: weather now, departures and load factor over the given departures, vessels."""
    r = ROUTES[route_id]
    row = latest.get(r["ports"][0]) or latest.get(r["ports"][1]) or {}
    wave, wind = row.get("wave"), row.get("wind")
    weather = weather_status(wave, wind, bool(row.get("suspended")))
    mine = [d for d in departures if d["route_id"] == route_id]
    sailed = [d for d in mine if d["status"] == "departed"]
    return {
        "id": route_id, "ports": r["ports"], "names": [PORTS[p]["name"] for p in r["ports"]], "strait": r["strait"],
        "crossing_hours": r["crossing"], "headway_minutes": round(headway_hours(route_id) * 60),
        "capacity": r["capacity"], "wave": wave, "wind": wind, "weather": weather,
        "weather_label": WEATHER_BANDS[weather], "departed": len(sailed), "cancelled": len(mine) - len(sailed),
        "vehicles_carried": sum(d["load_car"] + d["load_truck"] + d["load_motorcycle"] for d in sailed),
        "load_factor": round(100 * sum(d["load_units"] for d in sailed) / sum(d["capacity"] for d in sailed), 1)
        if sailed else None,
        "vessels": [vessel_view(v, route_id, vessels.get(v), now) for v in r["vessels"]],
    }


def _episodes(rows: list[dict], test, value) -> list[dict]:
    out, current = [], None
    for row in rows:
        if test(row):
            if current is None:
                current = {"start": row["timestamp"], "end": None, "values": []}
                out.append(current)
            current["values"].append(value(row))
        elif current is not None:
            current["end"] = row["timestamp"]
            current = None
    return out


def alerts(rows: list[dict]) -> list[dict]:
    """Long-queue, long-wait and sailing-suspended episodes, newest first.

    `rows` are port snapshots (as stored); suspensions are reported once per crossing.
    """
    by_port: dict[str, list[dict]] = {}
    for r in rows:
        by_port.setdefault(r["port_id"], []).append(assess(r))
    out = []
    for port_id, snaps in by_port.items():
        route_id = ROUTE_OF_PORT[port_id]
        base = {"port_id": port_id, "port": PORTS[port_id]["name"], "route_id": route_id}
        for ep in _episodes(snaps, lambda s: s["vehicles"] >= PORTS[port_id]["long_queue"], lambda s: s["vehicles"]):
            out.append({**base, "kind": "long_queue", "severity": "medium", "vehicles": max(ep["values"]),
                        "limit": PORTS[port_id]["long_queue"], **_times(ep)})
        for ep in _episodes(snaps, lambda s: s["wait_hours"] >= WAIT_ALERT_HOURS and s["departures_needed"] > 1,
                            lambda s: s["wait_hours"]):
            worst = max(ep["values"])
            out.append({**base, "kind": "long_wait", "severity": "high" if worst >= 2 * WAIT_ALERT_HOURS else "medium",
                        "wait_hours": worst, "limit": WAIT_ALERT_HOURS, **_times(ep)})
        if port_id == ROUTES[route_id]["ports"][0]:
            for ep in _episodes(snaps, lambda s: s["suspended"], lambda s: (s["wave"] or 0, s["wind"] or 0)):
                out.append({**base, "kind": "suspended", "severity": "high", "route": " – ".join(
                    PORTS[p]["name"] for p in ROUTES[route_id]["ports"]),
                    "wave": max(v[0] for v in ep["values"]), "wind": max(v[1] for v in ep["values"]), **_times(ep)})
    return sorted(out, key=lambda a: (a["active"], str(a["start"])), reverse=True)


def _times(ep: dict) -> dict:
    return {"start": ep["start"], "end": ep["end"], "active": ep["end"] is None, "timestamp": ep["start"]}
