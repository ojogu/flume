# Flume

> Managed media processing. Send a link or a file and a list of edits, get back finished media.

Flume downloads, trims, converts and combines video and audio, so you don't have to
run FFmpeg, queues or storage yourself. Use it through a **REST API** or in the
**browser**.

- **App:** [flume.ojogulabs.xyz](https://flume.ojogulabs.xyz)
- **API docs:** [flume.ojogulabs.xyz/docs](https://flume.ojogulabs.xyz/docs)
- **Engineering docs:** [`docs/`](./docs/README.md)

## What it does

- **13 operations**, chained in any order that makes sense: trim, cut, compress,
  transcode, resize, watermark, subtitle, mute, meme captions, join, extract audio,
  thumbnail and GIF.
- **Social media sources** through yt-dlp, including playlists, plus direct uploads.
- **Checks before it runs.** Bad pipelines are rejected at submission, before any
  compute is spent.
- **Background processing** with live status, cancel and retry.
- **Signed webhooks** with automatic retries.
- **Readable errors.** FFmpeg failures are explained in plain English.
- **A dashboard** for jobs, API keys and webhooks, with Google or magic-link sign-in.

A Telegram and WhatsApp bot is planned.

## Architecture

```mermaid
flowchart TD
  subgraph Clients
    Web["Web app<br/>React + Vite"]
    Dev["Developer's code"]
  end

  Web --> API["API<br/>FastAPI"]
  Dev -->|X-API-Key| API

  API --> PG[("PostgreSQL")]
  API --> Redis[("Redis<br/>cache")]
  API -->|publish job| MQ["RabbitMQ<br/>broker"]

  subgraph Workers["Celery workers"]
    Orch["Orchestrate"] --> DL["Download<br/>yt-dlp"] --> Ops["Process<br/>FFmpeg"]
    Hook["Send webhooks"]
  end

  MQ --> Workers
  Workers --> PG
  Workers --> Redis
  Workers -->|finished files| R2[("Cloudflare R2")]
  Hook -->|signed events| Dev

  API -.-> OTel["OpenTelemetry Collector"]
  Workers -.-> OTel
  OTel -.-> Tempo["Tempo<br/>traces"]
  OTel -.-> Loki["Loki<br/>logs"]
  OTel -.-> Prom["Prometheus<br/>metrics"]
  Tempo -.-> Grafana
  Loki -.-> Grafana
  Prom -.-> Grafana
```

More in [`docs/architecture.md`](./docs/architecture.md).

## Tech stack

| Layer | Technology |
|-------|-----------|
| Backend | Python, FastAPI, SQLAlchemy (async), Alembic |
| Workers | Celery, RabbitMQ |
| Data | PostgreSQL, Redis, Cloudflare R2 |
| Media | FFmpeg, yt-dlp |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, shadcn/ui |
| Docs site | Next.js, Fumadocs |
| Observability | OpenTelemetry, Grafana, Loki, Tempo, Prometheus |
| Delivery | Docker Compose, GitHub Actions, GHCR |

## Run it locally

You need Docker with Compose, a PostgreSQL database and a Cloudflare R2 bucket. For
migrations you also need [uv](https://docs.astral.sh/uv/).

1. **Clone the repo**

   ```bash
   git clone https://github.com/ojogu/flume.git
   cd flume
   ```

2. **Create `backend/.env`.** Every setting is defined in
   [`backend/src/utils/config.py`](./backend/src/utils/config.py). The ones without a
   default are required:

   | Group | Variables |
   |-------|-----------|
   | Data | `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CELERY_BEAT_INTERVAL` |
   | Tokens | `JWT_SECRET_KEY`, `JWT_ALGO`, `ACCESS_TOKEN_EXPIRY` (seconds), `REFRESH_TOKEN_EXPIRY` (days), `ENCRYPTION_KEY`, `API_KEY_PREFIX` |
   | URLs | `FRONTEND_URL`, `API_URL`, `REDIRECT_URL` |
   | Google sign-in | `CLIENT_ID`, `CLIENT_SECRET` |
   | Email | `RESEND_KEY`, `RESEND_MAIL` |
   | Bot | `TELEGRAM_KEY` (required at startup, not used yet) |

   Storage also needs `S3_URL`, `ACCESS_KEY_ID`, `SECRET_ACCESS_KEY` and
   `R2_BUCKET_NAME`.

3. **Create the shared network** (once). Compose expects it to exist:

   ```bash
   docker network create pgbouncer-net
   ```

4. **Apply migrations and start everything**

   ```bash
   make migrate-up
   make start
   ```

| Service | URL |
|---------|-----|
| Web app | http://localhost:5174 |
| API health | http://localhost:5001/health |
| API docs site | http://localhost:5175/docs |
| Grafana | http://localhost:3001 |
| Flower | http://localhost:5555 |

Run `make help` for the other commands.

## Project layout

```
flume/
├── backend/             # API, Celery workers, migrations
├── web/                 # React web app and dashboard
├── docs-site/           # Public API documentation
├── docs/                # Engineering docs, decisions and postmortems
├── docker-compose.yml   # Local stack
└── compose.prod.yaml    # Production app services
```

## Contributing

Branch from `main` and open a pull request. CI checks backend linting, migrations
and the web build. Merging to `main` deploys to production, as described in
[`docs/deploy.md`](./docs/deploy.md).

Commits follow [Conventional Commits](https://www.conventionalcommits.org/), for
example `fix(worker): handle FFmpeg timeout`. Lint the backend first:

```bash
cd backend && uv run ruff check .
```

## License

MIT
