# Ferry & Port Queue Monitor

**Pemantau Antrean Penyeberangan & Pelabuhan** for Indonesian ferry crossings.

Monitors ferry crossings such as Merak–Bakauheni and Ketapang–Gilimanuk: departures and arrivals,
vessel load, vehicle queues per port and category (cars, trucks, motorcycles), estimated waiting
time, and weather holds when waves or wind are too high to sail. It raises alerts for long queues,
long waits and suspended sailings.

> Week 7 of Nusantara Intel: one new open-source
> information system for Indonesia every week, built in public one step per day.

## Crossings

| Crossing | Water | Crossing time | Vessels (fictional) |
|----------|-------|---------------|---------------------|
| Merak – Bakauheni | Selat Sunda | about 2 h | 8 |
| Ketapang – Gilimanuk | Selat Bali | about 45 min | 6 |
| Padangbai – Lembar | Selat Lombok | about 4.5 h | 6 |
| Bajoe – Kolaka | Teluk Bone | about 8 h | 4 |

Ports are real; vessel names and every number are simulated.

## Assumptions

| What | Default | Basis |
|------|---------|-------|
| Sailing suspended | waves from 2.5 m or wind from 25 knots | BMKG "high" wave class; Beaufort 6 |
| Caution | waves from 1.25 m or wind from 16 knots | BMKG "moderate" wave class |
| Long wait alert | vehicles left behind by the next sailing and an estimated wait of 3 hours or more | configurable |
| Holiday peaks | Christmas & New Year ×1.6, Lebaran ×2.8 (trucks restricted) | configurable multiplier |

Real sailing decisions belong to the harbourmaster (Syahbandar/KSOP): verify the limits before
official use.

## Roadmap this week

- [x] Mon: scaffold, ports, crossings and data model
- [x] Tue: crossing simulator and storage
- [x] Wed: REST API, waiting times and alerts
- [x] Thu: dashboard
- [x] Fri: map and alerts panel
- [ ] Sat: Docker, tests and documentation
- [ ] Sun: live demo and v1.0 release

## License

MIT
