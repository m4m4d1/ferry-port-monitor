"""Ferry crossings, ports, vessels, demand and the thresholds behind alerts.

Ports and crossings are real; vessels are fictional and every number is simulated. Crossing
times, fleet sizes, deck capacities and demand are illustrative values in the right range for
each crossing, not operator data.

Weather holds: in Indonesia the harbourmaster (Syahbandar / KSOP) decides whether ferries may sail,
based on BMKG maritime forecasts. BMKG classes significant wave height as calm (0.1-0.5 m),
low (0.5-1.25 m), moderate (1.25-2.5 m), high (2.5-4 m) and very high (4-6 m). This system
assumes sailing is suspended from "high" waves (2.5 m) or from 25 knots of wind (Beaufort 6),
and shows "caution" from moderate waves (1.25 m) or 16 knots. Real limits depend on the vessel
and the harbourmaster: set FP_WAVE_LIMIT and FP_WIND_LIMIT for your case and verify before
official use.
"""
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("FP_DB", ROOT / "data" / "ferry.db"))

WIB = timezone(timedelta(hours=7))
WITA = timezone(timedelta(hours=8))

# `long_queue`: vehicles waiting at which the port counts as congested.
PORTS = {
    "merak": {"name": "Merak", "city": "Cilegon", "province": "Banten", "lat": -5.929, "lon": 105.996,
              "tz": "WIB", "long_queue": 1200},
    "bakauheni": {"name": "Bakauheni", "city": "Lampung Selatan", "province": "Lampung", "lat": -5.871,
                  "lon": 105.753, "tz": "WIB", "long_queue": 1100},
    "ketapang": {"name": "Ketapang", "city": "Banyuwangi", "province": "Jawa Timur", "lat": -8.144,
                 "lon": 114.398, "tz": "WIB", "long_queue": 600},
    "gilimanuk": {"name": "Gilimanuk", "city": "Jembrana", "province": "Bali", "lat": -8.164, "lon": 114.436,
                  "tz": "WITA", "long_queue": 550},
    "padangbai": {"name": "Padangbai", "city": "Karangasem", "province": "Bali", "lat": -8.531, "lon": 115.509,
                  "tz": "WITA", "long_queue": 300},
    "lembar": {"name": "Lembar", "city": "Lombok Barat", "province": "Nusa Tenggara Barat", "lat": -8.730,
               "lon": 116.073, "tz": "WITA", "long_queue": 300},
    "bajoe": {"name": "Bajoe", "city": "Bone", "province": "Sulawesi Selatan", "lat": -4.580, "lon": 120.385,
              "tz": "WITA", "long_queue": 150},
    "kolaka": {"name": "Kolaka", "city": "Kolaka", "province": "Sulawesi Tenggara", "lat": -4.050,
               "lon": 121.585, "tz": "WITA", "long_queue": 150},
}
PORT_IDS = set(PORTS)

# Each vessel shuttles: crossing, `dwell` hours of unloading and loading, crossing back.
# Departures per direction come every 2 x (crossing + dwell) / vessels hours.
# `capacity` is the vehicle deck in car-equivalent units; `demand` is vehicles per hour arriving
# at each port on an ordinary weekday (averaged over the day).
ROUTES = {
    "merak-bakauheni": {
        "ports": ["merak", "bakauheni"], "strait": "Selat Sunda", "crossing": 2.0, "dwell": 0.75, "capacity": 135,
        "vessels": ["KMP Sunda Bahari", "KMP Krakatau Jaya", "KMP Teluk Banten", "KMP Bahtera Lampung",
                    "KMP Mutiara Selat", "KMP Samudra Andalas", "KMP Cahaya Merak", "KMP Nusa Sejahtera"],
        "demand": {"merak": {"car": 55, "truck": 40, "motorcycle": 45},
                   "bakauheni": {"car": 50, "truck": 38, "motorcycle": 40}},
        "wave": 0.7, "wind": 10, "storm_chance": 0.012,
    },
    "ketapang-gilimanuk": {
        "ports": ["ketapang", "gilimanuk"], "strait": "Selat Bali", "crossing": 0.75, "dwell": 0.4, "capacity": 50,
        "vessels": ["KMP Blambangan Raya", "KMP Segara Dewi", "KMP Bali Dwipa", "KMP Ijen Lestari",
                    "KMP Jembrana Indah", "KMP Tirta Kencana"],
        "demand": {"ketapang": {"car": 30, "truck": 25, "motorcycle": 60},
                   "gilimanuk": {"car": 28, "truck": 24, "motorcycle": 55}},
        "wave": 0.6, "wind": 9, "storm_chance": 0.012,
    },
    "padangbai-lembar": {
        "ports": ["padangbai", "lembar"], "strait": "Selat Lombok", "crossing": 4.5, "dwell": 1.0, "capacity": 110,
        "vessels": ["KMP Rinjani Bahari", "KMP Agung Samudra", "KMP Sasak Jaya", "KMP Karangasem Permai",
                    "KMP Lombok Sentosa", "KMP Segara Anak"],
        "demand": {"padangbai": {"car": 13, "truck": 9, "motorcycle": 26},
                   "lembar": {"car": 12, "truck": 9, "motorcycle": 24}},
        "wave": 1.2, "wind": 13, "storm_chance": 0.03,
    },
    "bajoe-kolaka": {
        "ports": ["bajoe", "kolaka"], "strait": "Teluk Bone", "crossing": 8.0, "dwell": 1.5, "capacity": 80,
        "vessels": ["KMP Teluk Bone Jaya", "KMP Mekongga Bahari", "KMP Watampone Indah", "KMP Sultra Permai"],
        "demand": {"bajoe": {"car": 4.5, "truck": 3, "motorcycle": 7},
                   "kolaka": {"car": 4.3, "truck": 3, "motorcycle": 7}},
        "wave": 0.5, "wind": 8, "storm_chance": 0.01,
    },
}
ROUTE_OF_PORT = {p: rid for rid, r in ROUTES.items() for p in r["ports"]}

# Vehicle categories. `units`: deck space in car-equivalents; `deck_share`: the part of the deck
# kept for the category before leftover space is shared (an assumption, operators vary).
CATEGORIES = {
    "car": {"en": "Cars", "id": "Mobil", "units": 1.0, "deck_share": 0.4},
    "truck": {"en": "Trucks & buses", "id": "Truk & bus", "units": 2.5, "deck_share": 0.5},
    "motorcycle": {"en": "Motorcycles", "id": "Sepeda motor", "units": 0.25, "deck_share": 0.1},
}

# ---- thresholds (assumptions, see module docstring) ------------------------
WAVE_LIMIT = float(os.environ.get("FP_WAVE_LIMIT", "2.5"))        # m: sailing suspended
WIND_LIMIT = float(os.environ.get("FP_WIND_LIMIT", "25"))         # knots: sailing suspended
WAVE_CAUTION = 1.25                                               # m: BMKG "moderate"
WIND_CAUTION = 16.0                                               # knots
WAIT_ALERT_HOURS = float(os.environ.get("FP_WAIT_ALERT_HOURS", "3"))
BUSY_WAIT_HOURS = 1.0

PORT_BANDS = {
    "normal": {"en": "Normal", "id": "Normal", "color": "#1f9d6b"},
    "busy": {"en": "Busy", "id": "Padat", "color": "#d98a00"},
    "congested": {"en": "Congested", "id": "Macet", "color": "#c8102e"},
    "suspended": {"en": "Sailing suspended", "id": "Pelayaran ditunda", "color": "#6b3fa0"},
}
WEATHER_BANDS = {
    "calm": {"en": "Sailing", "id": "Berlayar"},
    "caution": {"en": "Caution", "id": "Waspada"},
    "suspended": {"en": "Suspended", "id": "Ditunda"},
}

# ---- busy periods ------------------------------------------------------------
# Day-of-week factors (Monday first): weekends bring more cars and motorcycles, fewer trucks.
WEEKDAY_FACTOR = {"car": [0.95, 0.9, 0.9, 0.95, 1.15, 1.25, 1.2], "motorcycle": [0.95, 0.9, 0.9, 0.95, 1.15, 1.25, 1.2],
                  "truck": [1.05, 1.05, 1.05, 1.05, 1.0, 0.9, 0.75]}
# Holiday peaks. Dates are approximate: take them from the official joint decree (SKB) on
# holidays and the transport ministry's mudik plan. Freight trucks are usually restricted
# around Lebaran, hence the lower truck multiplier.
PEAK_PERIODS = [
    {"key": "nataru", "en": "Christmas & New Year", "id": "Natal & Tahun Baru",
     "start": "2026-12-19", "end": "2027-01-04", "multiplier": 1.6, "truck_multiplier": 0.8},
    {"key": "lebaran", "en": "Lebaran homecoming (mudik)", "id": "Mudik Lebaran",
     "start": "2027-03-01", "end": "2027-03-18", "multiplier": 2.8, "truck_multiplier": 0.4},
]
PEAK_OVERRIDE = os.environ.get("FP_PEAK_MULTIPLIER")  # e.g. "2.5" to rehearse a Lebaran rush


def peak_at(ts: datetime) -> dict:
    """The holiday multiplier in force at `ts` (1.0 outside peak periods)."""
    if PEAK_OVERRIDE:
        m = float(PEAK_OVERRIDE)
        return {"key": "override", "en": "Manual peak multiplier", "id": "Pengali puncak manual",
                "multiplier": m, "truck_multiplier": min(1.0, m)}
    day = ts.astimezone(WIB).date()
    for p in PEAK_PERIODS:
        if date.fromisoformat(p["start"]) <= day <= date.fromisoformat(p["end"]):
            return p
    return {"key": None, "en": "Ordinary day", "id": "Hari biasa", "multiplier": 1.0, "truck_multiplier": 1.0}
