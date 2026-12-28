# Architecture

The high-level picture: what Flume is made of, how a job moves through it, and who
owns what. Start here, then follow the links for detail.

## What Flume Is

Flume is managed media processing: give it a link or a file and a list of
operations, and it returns the finished media.

| Surface | Status |
|---------|--------|
| **FlumeAPI**, a REST API for developers | Live |
| **Flume Web**, a browser editor at `/web` | Live |
| **Dashboard**, for API keys, jobs and webhooks | Live |
| **Flume Bot**, chat editing on Telegram and WhatsApp | Planned |

All of them share one backend.

## Vocabulary

- **Job:** one user request, from submission to completion. It has an ID, an owner
  and a status.
- **Pipeline:** the ordered operations inside a job.
- **Job step:** the execution of one operation, and the artifact it produced.

One job, one pipeline, many steps. The job is what the user sees; the steps are the
machinery.

## System Overview

```mermaid
flowchart LR
  Web["Web app<br/>React"] --> API["API<br/>FastAPI"]
  Dev["Developer's code"] --> API
  API --> DB[("PostgreSQL")]
  API --> Cache[("Redis")]
  API -->|publish job| MQ["RabbitMQ"]
  MQ --> W["Celery workers<br/>yt-dlp, FFmpeg"]
  W --> DB
  W --> Cache
  W --> R2[("Cloudflare R2")]
  W -->|signed webhooks| Dev
```

| Component | Technology | Role |
|---|---|---|
| API | FastAPI | Validates requests, saves jobs, never processes media |
| Broker | RabbitMQ | Carries tasks to workers |
| Workers | Celery | Download, process, upload, send webhooks |
| Cache | Redis | Cancel flags, token blacklist, cached LLM error summaries |
| Database | PostgreSQL, through PgBouncer | System of record |
| Storage | Cloudflare R2 | Uploads and finished files |
| Media | yt-dlp, FFmpeg | Fetching and processing |
| Frontend | React, Vite | Web app and dashboard |
| Public docs | Next.js, Fumadocs | `docs-site/` |

RabbitMQ is the broker and Redis is only a cache: see
[tradeoffs, section 2](./tradeoffs.md).

## Module Layout

```
backend/
├── src/
│   ├── main.py        # App entry point, mounts /v1 and /internal
│   ├── public/        # Routes and schemas for the public API (/v1)
│   ├── internal/      # Routes and schemas for the dashboard and admin (/internal)
│   ├── auth/          # Sign-in, JWTs, OAuth, magic link
│   ├── service/       # Business logic: jobs, validation, downloader, processor, storage
│   ├── model/         # SQLAlchemy models
│   ├── schema/        # Shared Pydantic schemas
│   ├── core/          # Dependencies, email, base exceptions
│   └── utils/         # Config, operation registry, logging, telemetry, crypto
├── celery_app/        # Worker tasks and queue config
├── migrations/        # Alembic
├── observability/     # Collector, Loki, Tempo, Prometheus and Grafana config
└── scripts/           # One-off scripts
```

## API Surface

Two sub-apps keep public and internal routes apart, so internal routes never appear
in the public API spec. The reasoning is in
[ADR 004](./ADRs/004-internal-vs-public-docs.md).

| Mount | For | Auth |
|-------|-----|------|
| `/v1` | Developers and anonymous web sessions | `X-API-Key` on most routes |
| `/internal` | Dashboard, signed-in web jobs, admin | JWT, except the sign-in routes |
| `/health`, `/health/ready` | Liveness and readiness checks | None |

Request and response details live in `docs-site/content/docs/api-reference/`. They
are not repeated here, so there is one copy to keep correct.

## Who Owns a Job

Every job and upload has a `user_id` (the owner, required). It may also have an
`api_key_id` (the key that created it).

| Who submitted it | `user_id` | `api_key_id` | Monthly limit |
|---|---|---|---|
| Signed-in web user | the user | empty | 20 per user |
| API caller | the key's owner | the key | 20 per key |
| Anonymous web visitor | the shared system user | the session key | 5 per key |

- The dashboard finds a user's jobs by `user_id`.
- The public API finds a caller's jobs by `api_key_id`.
- Webhooks belong to a key, so web jobs (no key) send none.
- Output files live under `outputs/{owner}/{job}/...`, where the owner is the key id
  if the job has a key, otherwise the user id (`build_output_key` in `service/storage.py`).
- Old accounts have a hidden API key named `web`. It is no longer created, stays hidden
  from the key list, and must not be deleted: old jobs still point at it.
- Why it works this way: see [postmortem 002](postmortem/002-first-web-job-reserved-key-name.md).

## Pipeline Flow

1. **Intake:** the API runs five validation gates and saves the job as `pending`.
2. **Dispatch:** the job ID goes to RabbitMQ and the API responds straight away.
3. **Orchestrate:** a worker reads the source metadata, checks the platform, and
   splits playlists into child jobs.
4. **Execute:** the source is downloaded, then each operation runs in order. Files
   between steps stay on local disk.
5. **Complete:** the final file goes to R2, the job becomes `succeeded`, and
   webhooks fire.

Full detail, including the operation registry and why validation works the way it
does: [design/pipeline.md](./design/pipeline.md).

## Upload Flow

```mermaid
sequenceDiagram
  participant C as Client
  participant A as API
  participant R as R2
  C->>A: POST /v1/uploads/presign
  A-->>C: Upload ID and presigned URL (1 hour)
  C->>R: PUT the file
  C->>A: POST /v1/uploads/{id}/complete
  A->>R: Check the file exists
  A-->>C: Confirmed, ready to use in a job
```

The file never passes through our server. An upload goes from `pending` to
`unattached` once confirmed, then `attached` when a job uses it. The reasoning is in
[ADR 005](./ADRs/005-upload.md) and [tradeoffs, section 12](./tradeoffs.md).

## Where to Go Next

- [design/pipeline.md](./design/pipeline.md): operations, validation and execution
- [design/yt-dlp-layer.md](./design/yt-dlp-layer.md): downloading, and why YouTube is hard
- [design/auth.md](./design/auth.md): API keys and dashboard sign-in
- [design/observability.md](./design/observability.md): logs, traces and metrics
- [deploy.md](./deploy.md): how code reaches production
