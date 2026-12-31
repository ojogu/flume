# StatLite monitoring

Branch `feat/statlite-monitoring` (commits `f196d4a`, `83ad22d`, `7c0fceb`).

### 0. Baseline
No baseline was recorded at the start.
1. **Old monitoring stack memory:** about 280 MB (owner figure, also in `docs/design/observability.md`). Not re-measured: those containers have been stopped since the reboot on 2026-12-29.
2. **API traffic and error charts:** none since that reboot. Grafana, Prometheus, Loki, Tempo and the collector all show `Exited` in `docker ps -a`.

### 1. Problem
I had no live view of Flume's traffic, errors or server load. The Grafana stack that provided it used about 280 MB on a server short of memory, and it stayed down after the reboot.

### 2. What I built
A small dashboard for API traffic, errors and average speed, plus the server's CPU, memory and disk.
1. The API counts every request in memory (`StatLiteMiddleware`) and serves the totals at `/statlite/metrics`. A background loop refreshes health every 30 seconds: database, Redis, broker, migrations and a Celery worker ping.
2. StatLite polls that endpoint every 30 seconds over the private Docker network and keeps 30 days of data in SQLite.
3. I open the charts through an SSH tunnel on `127.0.0.1:9095`. There is no public port.

### 3. Business value
1. I can see whether errors or slowness are a one-off or a trend.
2. It uses far less memory than the old stack, leaving more of the shared server for the app.
3. Only totals leave the API: no paths, users, headers or bodies.

### 4. Metrics
| | Before | After | Source |
|---|---|---|---|
| Monitoring memory | ~280 MB | 13.7 MiB, against a 128 MiB limit | Before: owner figure. After: `docker stats`, 2026-12-30, **Measured** |
| Endpoint tests | none | 8 tests in `backend/tests/test_statlite.py`, all passing | `python -m unittest discover tests`, **Measured** |
| API charts in prod | none | Not live until the branch is merged and deployed | `/statlite/metrics` returned 404 in prod on 2026-12-30 |

### 5. Decisions and trade-offs
1. **StatLite instead of Grafana and Prometheus.** About 280 MB down to about 14 MiB. I give up custom queries and per-endpoint numbers.
2. **Counters in memory in the API process.** No extra service. The counts are only right while the API runs one uvicorn worker.
3. **Hidden by header, not by login.** Requests carrying `X-Forwarded-For` or `X-Real-IP`, which Nginx adds, get a 404. This relies on Nginx always adding them.
4. **Its own Compose project.** App deploys never restart the dashboard. It is started by hand, outside the deploy.

### 6. What broke or what I would change
A second uvicorn worker would quietly split the counts, so each poll would show only one worker's numbers. The fix is a shared counter in Redis.

### 7. XYZ summary
I replaced a Grafana stack with a StatLite dashboard fed by an in-process metrics endpoint, to see Flume's traffic, errors and server load on a memory-short server, which cut monitoring memory from about 280 MB to 13.7 MiB.

### Hard interview questions
1. *Why not just keep Prometheus?* Memory on a small shared server; I didn't need custom queries.
2. *How do you stop the public reading the metrics?* The route returns 404 to proxied requests, the port is loopback only, and the payload holds only totals.
3. *What happens when you scale the API?* The in-memory counters break; move them to Redis or label them per worker.
