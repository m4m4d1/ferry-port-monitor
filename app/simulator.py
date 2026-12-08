"""Realistic simulated ferry operations for every crossing.

Vehicles arrive at each port by category at a rate that follows the day (trucks mostly at night,
cars and motorcycles by day), the day of the week (weekend trips) and holiday peaks such as
Lebaran. Each vessel shuttles back and forth on a fixed timetable; at departure it loads the queue
with a deck share per category (trucks first up to half the deck, then motorcycles and cars, then
any leftover space). Weather follows each strait's usual waves and wind with an afternoon wind
peak, seasonal monsoon factors, and occasional storms that push waves above the sailing limit:
departures in a storm are held and the queues grow until it passes.

Weather and timetables are derived from hashes of the route and time, so they are the same
whichever order the simulation runs in; queues carry on from one step to the next.

    python -m app.simulator --hours 72      # fill the database with 3 days of operations
"""
import argparse
import math
import random
from datetime import datetime, timedelta, timezone

from . import db
from .config import (CATEGORIES, PORTS, ROUTE_OF_PORT, ROUTES, WAVE_LIMIT, WEEKDAY_FACTOR, WIB, WIND_LIMIT, WITA,
                     peak_at)

SEED = 42
STEP = timedelta(minutes=5)
SNAPSHOT_MINUTES = 15
EPOCH = datetime(2026, 1, 1, tzinfo=WIB)
# Monsoon factors for waves and wind by month: the west monsoon (Dec-Feb) and the east monsoon
# (Jun-Aug) bring rougher seas than the transition months.
SEASON = {12: 1.3, 1: 1.35, 2: 1.3, 3: 1.1, 6: 1.15, 7: 1.25, 8: 1.2}


def _normalise(profile: list[float]) -> list[float]:
    mean = sum(profile) / len(profile)
    return [p / mean for p in profile]


HOURLY = {  # arrivals by local hour, relative to the daily mean
    "car": _normalise([0.5, 0.4, 0.3, 0.3, 0.4, 0.7, 1.0, 1.2, 1.3, 1.3, 1.3, 1.2,
                       1.2, 1.2, 1.2, 1.3, 1.3, 1.3, 1.2, 1.1, 1.0, 0.9, 0.8, 0.6]),
    "truck": _normalise([1.4, 1.4, 1.3, 1.2, 1.0, 0.8, 0.7, 0.7, 0.8, 0.8, 0.8, 0.8,
                         0.8, 0.8, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.5, 1.5]),
    "motorcycle": _normalise([0.3, 0.2, 0.2, 0.3, 0.6, 1.0, 1.4, 1.4, 1.2, 1.0, 1.0, 1.0,
                              1.0, 1.1, 1.2, 1.4, 1.5, 1.4, 1.2, 1.0, 0.9, 0.8, 0.6, 0.4]),
}


def local(port_id: str, ts: datetime) -> datetime:
    return ts.astimezone(WITA if PORTS[port_id]["tz"] == "WITA" else WIB)


def weather(route_id: str, ts: datetime, seed: int = SEED) -> tuple[float, float]:
    """Significant wave height (m) and wind speed (knots) on a crossing at `ts`."""
    r = ROUTES[route_id]
    t = local(r["ports"][0], ts)
    season = SEASON.get(t.month, 1.0)
    daily = math.sin((t.hour + t.minute / 60 - 9) / 24 * 2 * math.pi)  # afternoon sea breeze
    hour = ts.replace(minute=0, second=0, microsecond=0)
    noise = random.Random(f"{seed}:noise:{route_id}:{hour.isoformat()}")
    wave = r["wave"] * season * (1 + 0.15 * daily) + noise.gauss(0, 0.06)
    wind = r["wind"] * season * (1 + 0.3 * daily) + noise.gauss(0, 1.0)
    block = hour - timedelta(hours=hour.hour % 3)
    for back in range(0, 21, 3):
        start = block - timedelta(hours=back)
        rng = random.Random(f"{seed}:storm:{route_id}:{start.isoformat()}")
        if rng.random() < r["storm_chance"] * season:
            length = rng.uniform(6, 18)
            elapsed = (ts - start).total_seconds() / 3600
            if 0 <= elapsed < length:
                s = math.sin(math.pi * elapsed / length)
                wave = max(wave, wave + (rng.uniform(2.2, 3.8) - wave) * s)
                wind = max(wind, wind + (rng.uniform(18, 34) - wind) * s)
    return round(max(0.1, wave), 2), round(max(0.0, wind), 1)


def suspended(wave: float | None, wind: float | None) -> bool:
    return (wave is not None and wave >= WAVE_LIMIT) or (wind is not None and wind >= WIND_LIMIT)


def cycle_hours(route_id: str) -> float:
    r = ROUTES[route_id]
    return 2 * (r["crossing"] + r["dwell"])


def headway_hours(route_id: str) -> float:
    """Time between departures in one direction."""
    return cycle_hours(route_id) / len(ROUTES[route_id]["vessels"])


def departures_between(route_id: str, t0: datetime, t1: datetime) -> list[dict]:
    """Scheduled departures in (t0, t1], both directions, in time order."""
    r = ROUTES[route_id]
    cycle = timedelta(hours=cycle_hours(route_id))
    out = []
    for i, vessel in enumerate(r["vessels"]):
        first = EPOCH + i * cycle / len(r["vessels"])
        for direction, offset in ((0, timedelta(0)), (1, cycle / 2)):
            base = first + offset
            m = math.floor((t0 - base) / cycle)
            while True:
                sched = base + m * cycle
                if sched > t1:
                    break
                if sched > t0:
                    a, b = r["ports"] if direction == 0 else r["ports"][::-1]
                    out.append({"route_id": route_id, "vessel": vessel, "from_port": a, "to_port": b,
                                "scheduled": sched, "arrival": sched + timedelta(hours=r["crossing"])})
                m += 1
    return sorted(out, key=lambda d: d["scheduled"])


def load(queue: dict[str, float], capacity: float) -> dict[str, int]:
    """Vehicles that board one departure: each category's deck share first, then leftover space."""
    take = {c: 0 for c in CATEGORIES}
    space = capacity
    for c, spec in sorted(CATEGORIES.items(), key=lambda kv: -kv[1]["deck_share"]):
        n = min(int(queue[c]), int(capacity * spec["deck_share"] / spec["units"]))
        take[c] = n
        space -= n * spec["units"]
    for c in ("truck", "car", "motorcycle"):
        extra = min(int(queue[c]) - take[c], int(space / CATEGORIES[c]["units"] + 1e-9))
        if extra > 0:
            take[c] += extra
            space -= extra * CATEGORIES[c]["units"]
    return take


def arrival_rate(port_id: str, category: str, ts: datetime) -> float:
    """Vehicles per hour of one category arriving at a port at time `ts`."""
    route = ROUTES[ROUTE_OF_PORT[port_id]]
    t = local(port_id, ts)
    peak = peak_at(ts)
    mult = peak["truck_multiplier"] if category == "truck" else peak["multiplier"]
    return (route["demand"][port_id][category] * HOURLY[category][t.hour]
            * WEEKDAY_FACTOR[category][t.weekday()] * mult)


def poisson(lam: float, rng: random.Random) -> int:
    if lam > 30:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


class Sim:
    """Queues at every port, advanced in 5-minute steps."""

    def __init__(self, start: datetime, seed: int = SEED, queues: dict | None = None):
        self.rng = random.Random(seed)
        self.seed = SEED
        self.t = start.replace(second=0, microsecond=0)
        self.queues = queues or {
            p: {c: float(round(arrival_rate(p, c, self.t) * self.rng.uniform(0.2, 0.8))) for c in CATEGORIES}
            for p in PORTS}
        self.arrived = {p: 0 for p in PORTS}
        self.boarded = {p: 0 for p in PORTS}

    def step(self) -> list[dict]:
        t1 = self.t + STEP
        for p in PORTS:
            for c in CATEGORIES:
                n = poisson(arrival_rate(p, c, self.t) * STEP.total_seconds() / 3600, self.rng)
                self.queues[p][c] += n
                self.arrived[p] += n
        out = []
        for route_id, r in ROUTES.items():
            for d in departures_between(route_id, self.t, t1):
                wave, wind = weather(route_id, d["scheduled"], self.seed)
                d["id"] = f"{route_id}-{d['scheduled'].astimezone(timezone.utc):%Y%m%d%H%M}-{d['from_port']}"
                d["capacity"] = r["capacity"]
                if suspended(wave, wind):
                    d.update(status="cancelled", load_car=0, load_truck=0, load_motorcycle=0, load_units=0)
                else:
                    take = load(self.queues[d["from_port"]], r["capacity"])
                    for c, n in take.items():
                        self.queues[d["from_port"]][c] -= n
                    self.boarded[d["from_port"]] += sum(take.values())
                    d.update(status="departed", load_car=take["car"], load_truck=take["truck"],
                             load_motorcycle=take["motorcycle"],
                             load_units=round(sum(n * CATEGORIES[c]["units"] for c, n in take.items()), 2))
                out.append(d)
        self.t = t1
        return out

    def snapshot(self) -> list[dict]:
        rows = []
        for p in PORTS:
            wave, wind = weather(ROUTE_OF_PORT[p], self.t, self.seed)
            q = self.queues[p]
            rows.append({"port_id": p, "timestamp": self.t, "queue_car": int(q["car"]), "queue_truck": int(q["truck"]),
                         "queue_motorcycle": int(q["motorcycle"]), "arrived": self.arrived[p],
                         "boarded": self.boarded[p], "wave": wave, "wind": wind, "suspended": suspended(wave, wind)})
            self.arrived[p] = self.boarded[p] = 0
        return rows

    def run(self, until: datetime, snapshot_minutes: int | None = SNAPSHOT_MINUTES) -> dict:
        """Advance to `until`; snapshots every `snapshot_minutes`, or only at the end if None."""
        status, deps = [], []
        while self.t + STEP <= until:
            deps += self.step()
            if snapshot_minutes and int(self.t.timestamp() // 60) % snapshot_minutes == 0:
                status += self.snapshot()
        if not snapshot_minutes:
            status += self.snapshot()
        return {"status": status, "departures": deps}

    @classmethod
    def restore(cls, seed: int | None = None) -> "Sim":
        """Carry on from the latest queues in the database."""
        latest = db.latest_by_port()
        now = datetime.now(timezone.utc)
        stamps = [datetime.fromisoformat(r["timestamp"]) for r in latest.values()]
        start = max(stamps + [now - timedelta(hours=6)]) if stamps else now
        queues = {p: {"car": float(r["queue_car"]), "truck": float(r["queue_truck"]),
                      "motorcycle": float(r["queue_motorcycle"])} for p, r in latest.items()}
        sim = cls(min(start, now), seed if seed is not None else random.randrange(1 << 30),
                  queues if len(queues) == len(PORTS) else None)
        return sim


def store(result: dict) -> int:
    db.upsert_departures(result["departures"])
    return db.insert_status(result["status"])


def start_sim(hours: float = 72, seed: int = SEED) -> tuple[Sim, int]:
    """Store `hours` of operations ending now; returns the running simulation and the snapshots stored."""
    end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end -= timedelta(minutes=end.minute % 5)
    db.init_db()
    sim = Sim(end - timedelta(hours=hours), seed)
    return sim, store(sim.run(end))


def backfill(hours: float = 72, seed: int = SEED) -> int:
    """Store `hours` of operations ending now; returns the number of port snapshots."""
    return start_sim(hours, seed)[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the database with simulated ferry operations.")
    parser.add_argument("--hours", type=float, default=72)
    args = parser.parse_args()
    n = backfill(args.hours)
    print(f"stored {n} port snapshots in {db.db_path()}")


if __name__ == "__main__":
    main()
