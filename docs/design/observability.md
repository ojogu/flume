# Observability

How logs, traces and metrics leave the app and reach Grafana.

![High-level diagram](images/image.png)

| Signal | Source | Stored in |
|--------|--------|-----------|
| **Traces** | FastAPI routes, outgoing httpx calls, Celery tasks | Tempo, kept 48 hours |
| **Metrics** | Auto-instrumentation | Prometheus |
| **Logs** | structlog and standard logging | Loki |

Everything goes through the OpenTelemetry Collector. The app knows one address
(`otel-collector:4317`), so a storage backend can be swapped without touching
application code.

## Setup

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

## Data flow

![Observability data flow diagram](images/image-9.png)

The collector config is `backend/observability/otel-collector.yaml`. It limits
memory, batches, then forwards each signal. Logs also get a `service.environment`
attribute.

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
| OTel | Structured | Collector, then Loki |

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

| Tool | Local address | Use it for |
|------|---------------|------------|
| Grafana | `http://localhost:3001` | Logs, traces and metrics |
| Flower | `http://localhost:5555` | Celery tasks. The first tasks of a job use its ID as the task ID. |

Start from a log line in Loki and follow its `trace_id` to the trace in Tempo. The
data sources are set up in `backend/observability/grafana-datasources.yaml`.
