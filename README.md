# Ferry & Port Queue Monitor

**Pemantau Antrean Penyeberangan & Pelabuhan** for Indonesian ferry crossings.

Monitors ferry crossings such as Merak–Bakauheni and Ketapang–Gilimanuk: departures and arrivals,
vessel load, vehicle queues per port and category (cars, trucks, motorcycles), estimated waiting
time, and weather holds when waves or wind are too high to sail. It raises alerts for long queues,
long waits and suspended sailings.

> Week 7 of Nusantara Intel: one new open-source
> information system for Indonesia every week, built in public one step per day.

**Live demo:** https://m4m4d1.github.io/ferry-port-monitor/ (simulated data)

## Features

- **4 crossings, 8 ports**: Merak–Bakauheni (Selat Sunda), Ketapang–Gilimanuk (Selat Bali),
  Padangbai–Lembar (Selat Lombok) and Bajoe–Kolaka (Teluk Bone), with 24 fictional vessels.
- **Vehicle queues** per port and category, with the **estimated waiting time** for each category.
- **Departure board**: sailed and weather-held departures with deck load, and the timetable for
  the next hours; vessel positions (sailing, at port, held).
- **Weather holds** from wave height and wind on each crossing, with configurable limits.
- **Busy periods**: weekends and holiday peaks (Christmas & New Year, Lebaran homecoming) as
  demand multipliers, plus a manual multiplier to rehearse a peak.
- **Alerts** as episodes: long queue, long wait, sailing suspended.
- **Bilingual dashboard** (English / Bahasa Indonesia) with a map of ports and crossings, times
  shown in each port's own zone (WIB or WITA).
- **REST API** with interactive docs at `/docs`, including an endpoint for queue counts from port
  gates, cameras or ticket booths.
- **Simulator** with daily and weekly demand patterns, a shuttle timetable per crossing, deck
  loading rules and storms, so the system runs out of the box.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000 for the dashboard and http://localhost:8000/docs for the API.
On first start the database is filled with 72 hours of simulated operations, and the simulation
then follows the clock, adding a snapshot of every port every 15 minutes.

With Docker:

```bash
docker build -t ferry-port-monitor .
docker run -p 8000:8000 -v fp-data:/data ferry-port-monitor
```

## Configuration

| Variable | Default | Meaning |
|----------|---------|---------|
| `FP_DB` | `data/ferry.db` | SQLite database file |
| `FP_SIMULATE` | `1` | `0` turns the simulator off (use with real queue counts) |
| `FP_SIM_INTERVAL` | `60` | Seconds between simulator updates |
| `FP_API_KEY` | not set | If set, `POST /api/observations` needs the header `X-API-Key` |
| `FP_WAVE_LIMIT` | `2.5` | Significant wave height (m) from which sailing is suspended |
| `FP_WIND_LIMIT` | `25` | Wind speed (knots) from which sailing is suspended |
| `FP_WAIT_ALERT_HOURS` | `3` | Estimated wait (hours) that raises a long-wait alert |
| `FP_PEAK_MULTIPLIER` | not set | Force a demand multiplier, e.g. `2.5` to rehearse Lebaran |

Ports, crossings, vessels, deck capacity, demand and holiday dates live in `app/config.py`.

## API

| Method | Path | Returns |
|--------|------|---------|
| GET | `/api/ports` | Every port with its queue, waiting times, status and next departure |
| GET | `/api/ports/{id}` | One port with the next departures and the last 12 hours of departures |
| GET | `/api/ports/{id}/history?hours=72` | Queue, waiting time and weather snapshots |
| GET | `/api/routes?hours=24` | Crossings with weather, sailings, load factor and vessels |
| GET | `/api/departures?hours=12&port=&upcoming_hours=3` | Recent departures and the coming timetable |
| GET | `/api/summary` | Vehicles queuing, longest wait, sailings, load factor, holds, peak |
| GET | `/api/alerts?hours=24` | Long-queue, long-wait and suspension episodes |
| GET | `/api/meta` | Ports, crossings, categories, thresholds and peak periods |
| POST | `/api/observations` | Store queue counts (and weather) at a port; returns its status |

Send queue counts from a port gate:

```bash
curl -X POST http://localhost:8000/api/observations \
  -H "Content-Type: application/json" \
  -d '{"port_id": "merak", "queue_car": 420, "queue_truck": 310, "queue_motorcycle": 260, "wave": 1.4, "wind": 14}'
```

Add `"suspended": true` when the harbourmaster has stopped sailings, whatever the measured weather.

## How waiting time and status are worked out

Deck space is counted in car-equivalent units: a car is 1, a truck or bus 2.5, a motorcycle 0.25.
At each departure trucks may take up to half the deck, cars 40 % and motorcycles 10 %, and any
space left over goes to whoever is still waiting. The estimated wait loads the current queue onto
the coming departures in the same way: if the last car boards on the k-th departure, cars wait
about (k − 0.5) × the time between departures.

Waiting for the next departure is not congestion: on Bajoe–Kolaka, with a sailing every few hours,
everyone waits a while. A port only counts as busy or congested when vehicles are *left behind*,
that is, the queue is longer than the next departure can take.

| Port status | Rule |
|-------------|------|
| Normal | everyone fits on the next departure, or the wait is under 1 hour |
| Busy | vehicles left behind and a wait of 1 hour or more |
| Congested | vehicles left behind and a wait of 3 hours or more, or more vehicles than the port's long-queue limit |
| Sailing suspended | waves of 2.5 m or more, or wind of 25 knots or more, on the crossing |

The weather limits follow the BMKG wave classes (moderate 1.25–2.5 m shows as "caution", high
from 2.5 m stops sailing) and Beaufort 6 for wind. They are assumptions: real limits depend on the
vessel and the decision is the harbourmaster's (Syahbandar/KSOP).

Busy periods multiply arrivals: weekends (cars and motorcycles up to ×1.25, trucks down),
Christmas & New Year ×1.6 and the Lebaran homecoming ×2.8 with trucks ×0.4 because freight is
usually restricted. Holiday dates are approximate; take them from the official decree.

## Tests

```bash
pytest -q
```

## Notes

The ports are real, the vessels are fictional and every number is simulated: crossing times,
fleet sizes, deck capacity and demand are illustrative, not operator data. Verify the weather
limits and holiday dates before official use.

## Built this week

- [x] Mon: scaffold, ports, crossings and data model
- [x] Tue: crossing simulator and storage
- [x] Wed: REST API, waiting times and alerts
- [x] Thu: dashboard
- [x] Fri: map and alerts panel
- [x] Sat: Docker, tests and documentation
- [x] Sun: live demo and v1.0 release

## License

MIT
