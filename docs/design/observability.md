# Observability

How we find out that something is wrong with Flume, and how we work out why.

**Jarvis tells us, Sentry shows where the time went, StatLite shows the bigger picture.**

## What each service does

| Service | Job | Question it answers | Runs on | Status |
|---------|-----|---------------------|---------|--------|
| **Jarvis** | Sends every alert to the Telegram Products topic, plus an 08:30 summary | What needs my attention? | Its own server | Live |
| **StatLite** | Charts: API traffic, errors, average speed, and the server's CPU, memory and disk | Is this normal? Is it getting worse? | Flume's server | Live |
| **Sentry** | Traces: the steps inside a request and how long each took. Also checks the site from outside | Which step was slow? | Sentry, EU region | Traces live. Outside check planned |
| **`app.log`** | The full story of each request and job, searched by an agent | What exactly happened? | Flume's server | Live. Rotated daily and kept 30 days by `ops/log_alerts.py` |

StatLite charts the whole machine because CPU, memory and disk are shared: another
project filling the disk takes Flume down too. It does not monitor the other projects.

## How alerts travel

```mermaid
flowchart LR
  APP["Flume API and worker"] -->|"errors, slow requests"| LOG["app.log"]
  LOG --> SCRIPT["Script on Flume's server<br/>groups repeats, strips personal data"]
  HOST["Containers, health URLs,<br/>disk, memory"] --> SCRIPT
  SCRIPT -->|"signed HTTPS"| JARVIS["Jarvis"]
  JARVIS --> TG["Telegram, Products topic"]
  APP -->|"counts and timings"| STAT["StatLite charts"]
  APP -->|"traces"| SENTRY["Sentry"]
  JARVIS -.->|"link"| STAT
  JARVIS -.->|"link"| SENTRY
```

The script is `ops/log_alerts.py`, run by cron every minute. A repeating fault is one alert,
then at most one reminder an hour with the count. It sends the error, the code line, and the
job or request ID, never the full traceback. Jarvis posts new alerts on its 5-minute check.
It also warns when disk or memory stays at 90% for 5 minutes, until it drops below 85%.
Jarvis repeats a down or nearly-full alert every 6 hours until it is fixed.
Setup is in [deploy.md](../deploy.md).

There is one route into Jarvis. Nothing depends on Sentry to raise an alert.

## What raises an alert

| Event | Log level | Alert |
|-------|-----------|-------|
| 500 response | Error | Yes |
| Job or email failure on our side | Error | Yes |
| API request slower than 3 seconds | Warning, marked as slow | Yes |
| Container, database, Redis, RabbitMQ or site down | n/a | Yes, with reminders until fixed |
| Disk or memory nearly full | n/a | Yes, with reminders until fixed |
| Any 4xx, private video, bad link | Warning | No |

Background jobs are exempt from the 3-second rule. Downloads are slow by nature.

## Typical workflows

**Something breaks.** Jarvis posts the error with its job or request ID and how many times
it happened. An agent searches `app.log` for that ID. StatLite shows whether it is a
one-off or a trend.

**Something is slow.** Jarvis posts which request was slow, with a trace link if one was
recorded. The Sentry trace shows which step took the time. StatLite shows whether the
server was busy at that moment.

**The server is in trouble.** Jarvis warns about disk or memory. The StatLite charts show
whether it filled slowly or suddenly. Jarvis reminds until it recovers.

**Nothing is wrong.** Jarvis posts the 08:30 summary. Ask it for Flume's status or the
charts link at any time.

## Why we chose this

| Chosen | Instead of | Why | What we give up |
|--------|------------|-----|-----------------|
| StatLite for charts | Grafana and Prometheus | About 20 MB of memory instead of about 280 MB for the whole old stack, on a server short of it | Custom queries, exact numbers per endpoint |
| Sentry for traces | Tempo | Nothing to host, and it can show slow database queries | Timings leave our server, and the free plan has a monthly limit |
| `app.log` searched by an agent | Loki | Nobody searched Loki by hand | A search page |
| Errors sent to Jarvis from the log | Sentry alerts | Sentry's free plan alerts by email only. This also works when Sentry is down | We maintain a small script |
| Flume reports its own slow requests | Paying for Sentry's Team plan | Free, and it uses the same route as errors | Alerts say what was slow, not why |
| Jarvis | A new alert bot | It already watched Flume every 5 minutes and posts to Telegram | Alerts stop if Jarvis's server is down |

If Jarvis's own server goes down, Sentry's outside check still emails us about Flume.

## Rules

- `ERROR` means someone should look at it. Mistakes by users are warnings.
- Emails, tokens and links are removed before anything goes to Jarvis or Sentry.
- Sentry gets timings only. `strip_span()` in `backend/src/utils/sentry.py` keeps a short list
  of allowed fields and drops the rest. Add to that list, never replace it with a block list.
- Flume has its own Sentry project and `SENTRY_DSN`. It shares the free plan's limits with FDS.
- Sentry is off when `APP_ENV` is `dev` or `SENTRY_DSN` is empty. The dev stack reads the same
  `.env`, so its key alone must not start it.

---

## Logging

Code logs through structlog. Each event gains shared fields, then goes to three
places at once.

![Logging overview](images/image-3.png)

### Processors

These run before rendering and add metadata to every event.

![Structlog processors](images/image-4.png)

One processor is newer than the diagrams: `stringify_uuid_values` runs right after
`merge_contextvars`, because the OTel exporter rejects raw UUID objects.

### Handlers

![Handler pipeline](images/image-5.png)

| Handler | Format | Destination |
|---------|--------|-------------|
| Console | Readable text | stdout |
| File | JSON | `backend/logs/app.log` |
| OTel | Structured | Collector, then Loki (old stack) |

structlog does not render anything itself. Each handler has its own formatter,
which is why the console can be readable while the file stays clean JSON.

`configure_structlog()` clears existing handlers, so it must run after
`setup_telemetry()` and add the OTel handler back.

![OTel log setup](images/image-7.png)

### Request context

`RequestContextMiddleware` binds `request_id`, `method` and `path` to every log
line in a request. It uses the caller's `X-Request-ID` if there is one, and clears
the context afterwards so nothing leaks into the next request.

![Context flow](images/image-6.png)

An event from call to output:

![Event transformation](images/image-8.png)

### Log level

| `APP_ENV` | Level | Console colours |
|-----------|-------|-----------------|
| `dev` (default) | `DEBUG` | Yes |
| anything else | `INFO` | No |

`compose.prod.yaml` sets `APP_ENV=prod`. It is not set in `backend/.env`, because the
dev stack reads that file too.

Never log tokens, sign-in codes or connection URLs. Log an ID or an email instead.

---

## Looking things up

| Tool | Address | Use it for |
|------|---------|------------|
| Jarvis | Telegram, Products topic | Alerts and current status |
| StatLite | `https://metric.ojogulabs.xyz`, with a password | Charts |
| `app.log` | `backend/logs/app.log` on the server | Everything about one job: `grep "<job-id>" backend/logs/app.log` |
| Flower | `http://localhost:5555` through a tunnel | Celery tasks. The first tasks of a job use its ID as the task ID |

---

## StatLite

A small dashboard for the API (health, traffic, errors, average latency) and the
server (CPU, memory, disk). It runs as its own Compose project, so app deploys do not
touch it:

```bash
docker compose -p flume_monitoring -f compose.monitoring.yaml up -d
```

Open it at `https://metric.ojogulabs.xyz`. StatLite has no login of its own, so its port is
loopback only and Nginx asks for the password (`ops/nginx/metric.conf`, installed as in
[deploy.md](../deploy.md#charts-address)). If Nginx is down, use a tunnel and browse to
`http://localhost:9095`:

```bash
ssh -N -L 9095:127.0.0.1:9095 <user>@<server>
```

### How Nginx fits in

Nginx is the front door. It is the only thing on this server that takes web traffic from
outside (ports 80 and 443), for Flume and every other site here. StatLite listens on
`127.0.0.1:9095`, which only programs on this server can reach, so Nginx passes requests on:

```
Your phone → metric.ojogulabs.xyz → Nginx (443) → StatLite (127.0.0.1:9095)
```

**What it adds**

- **Password:** without it, anyone with the link could see the charts.
- **HTTPS:** encrypts the page and the password.
- **Login limit:** slows down anyone guessing passwords.

**What it does not affect**

- **Collecting data:** StatLite reads Flume's numbers over Docker's internal network. If
  Nginx went down, it would keep recording, but the page would not open.
- **Jarvis alerts:** this server sends its reports out, so they do not come in through Nginx.
- **Other sites:** the charts have their own config file. All sites share one Nginx, so run
  `nginx -t` before every reload.

**Why not open StatLite's port to the internet?** There would be no password or HTTPS.

**Why `metric.conf` and not `flume.conf`?** Nginx would treat both the same. A separate file
matches the one-file-per-address habit here (`flume.conf`, `api.flume.conf`), can be removed
without touching Flume's own site, and fits what StatLite shows: the whole server, not just
Flume.

### Where the numbers come from

The API serves the numbers at `/statlite/metrics` (`backend/src/utils/statlite.py`).
Requests that came through Nginx get a 404. The payload is totals only: no paths,
users, headers or bodies.

- **Health** is `DOWN` when the database, Redis, broker or migrations check fails, or
  when no Celery worker answers a ping. It refreshes every 30 seconds. R2 is ignored.
- **Counters are per process.** Running more than one uvicorn worker would break them.
- **Not covered:** errors with tracebacks, failed jobs, queue depth, swap, and
  individual containers.
- StatLite does not send alerts. Jarvis does.

---

## Sentry

`init_sentry()` in `backend/src/utils/sentry.py` starts tracing in the API and the worker.

- **What a trace shows:** the request or job, then each database query, Redis call, outgoing
  request, file storage call and `ffmpeg` run inside it, with how long each took. A job
  carries on the trace of the request that started it.
- **Find a job:** search traces for `messaging.message.id:<job id>`.
- **Not sent:** errors (Jarvis gets those), full links, commands, Redis keys, file names, IP
  addresses, headers and request bodies. Links are cut down to the site, such as `telegram.org`.
- **How much:** every request and job except health checks. Set `SENTRY_TRACES_SAMPLE_RATE`
  below 1 in `backend/.env` if the free plan's 5 million steps a month run low.

---

## Old stack: Grafana, Prometheus, Loki and Tempo

**Being removed.** Its containers have been stopped since the server rebooted on
2026-12-29. The code below still runs until the removal step, so it is documented here.

![High-level diagram](images/image.png)

| Signal | Source | Stored in |
|--------|--------|-----------|
| **Traces** | FastAPI routes, outgoing httpx calls, Celery tasks | Tempo, kept 48 hours |
| **Metrics** | Auto-instrumentation | Prometheus |
| **Logs** | structlog and standard logging | Loki |

Everything goes through the OpenTelemetry Collector. The app knows one address
(`otel-collector:4317`), so a storage backend can be swapped without touching
application code.

### Setup

`setup_telemetry()` in `backend/src/utils/telemetry.py` registers the trace, metric
and log providers. All three export in batches over gRPC.

- **API:** called when `main.py` loads, as service `flume-api`. Each sub-app
  (`/v1`, `/internal`) is instrumented separately.
- **Workers:** called in `celery_app/celery.py` when each worker process starts, as
  service `flume-worker`. It must run **after** Celery forks, because the exporter's
  background threads do not survive a fork.

There are no hand-written spans or custom metrics.

| Instrumentor | Captures |
|--------------|----------|
| `FastAPIInstrumentor` | Method, route, status code, latency |
| `HTTPXClientInstrumentor` | Outgoing HTTP calls, as child spans |
| `CeleryInstrumentor` | Task execution, workers only |
| `LoggingInstrumentor` | Adds trace context to log records |

The Redis and SQLAlchemy instrumentation packages are installed but not switched
on, so cache and database calls do not appear as spans.

![Auto-instrumentation](images/image-2.png)

### Data flow

![Observability data flow diagram](images/image-9.png)

The collector config is `backend/observability/otel-collector.yaml`. It limits
memory, batches, then forwards each signal. Logs also get a `service.environment`
attribute.
