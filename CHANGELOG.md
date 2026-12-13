# Changelog

## 1.0.0

First release.

- Live demo on GitHub Pages, built from a static snapshot of the API (`python -m app.export_demo`).
- Dockerfile, tests for the observation ingest endpoint and API key, and full documentation.
- Map of ports (colour by status, size by queue) and crossings (dashed when on hold), and a 24-hour alerts panel.
- Bilingual (EN/ID) dashboard: summary, port table, port detail with 72-hour queue and wave chart, departure board,
  crossings and vessels.
- REST API: ports, history, crossings, departures, summary, alerts and an observation ingest endpoint (`/docs` for details).
- Estimated waiting time per vehicle category, port status (normal, busy, congested, suspended) and alert episodes.
- Crossing simulator with daily and weekly demand, shuttle timetables, deck loading and storms, and SQLite storage
  (`python -m app.simulator --hours 72`).
- Project scaffold, 4 ferry crossings and 8 ports, vessels, vehicle categories, weather limits, holiday peaks and the port observation data model.
