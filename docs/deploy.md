# Flume deployment guide

How code gets from `git push` to `https://flume.ojogulabs.xyz`. Modelled on
`projects/immiro/docs/deploy.md`; the pipeline shape is the same, the details differ
where flume differs (monorepo, Celery + RabbitMQ, no tests yet, no migration baseline).

- **Part A: How deploys work.** 1 Shape, 2 Environments, 3 Images, 4 Branch and PR flow, 5 What CI checks, 6 What each deploy does, 7 Rollback, 8 Secrets
- **Part B: Quick reference.** 9 Cheat sheet, 10 Troubleshooting, 11 Gotchas

## Status

| Piece | State |
| --- | --- |
| `.github/workflows/ci.yml` (PR checks) | Done |
| `docs/deploy.md` (this file) | Done |
| `compose.prod.yaml` (image-based prod stack) | Written |
| `.github/workflows/deploy.yml` (build, push, SSH deploy) | Written |
| Cutover | Happens on the first merge to `main` that contains these files |

Before the cutover, production is the dev `docker-compose.yml` stack running on the VPS
(bind-mounted `src/`, `uvicorn --reload`), deployed by hand with `make deploy`. The first
`deploy.yml` run replaces its app containers (section 6). After that, deploys are automatic
and `make deploy` must not be used for the app services.

`compose.prod.yaml` runs `backend`, `worker`, `beat`, `flower`, `frontend`, `cache` (Redis)
and `queue` (RabbitMQ), all with `restart: unless-stopped` so they return after a reboot.
The observability stack, `pot-provider` and `docs` keep running from the
dev compose project `flume`. Do not start `cache` or `queue` from that project on the VPS:
they would answer to the same names as the prod ones. The prod stack joins its networks (`flume_observability`,
`flume_app`) and volume (`flume_workspaces`) as external resources.

**Part A: How deploys work**

## 1. The shape

```mermaid
flowchart TD
  P[Branch + PR: ci.yml runs lint, migrations check, web build] --> A[Merge to main]
  A --> B[deploy.yml: runs ci.yml again as the gate]
  B --> C["Build backend + web images, push to GHCR<br/>tags :main and :sha-commit"]
  C --> D[SSH into the VPS, pull, up -d, health-gate]
  D --> E["Host Nginx<br/>/etc/nginx/conf.d/flume.conf, TLS via certbot"]
  E -->|"/v1/*"| F["Backend 127.0.0.1:5001"]
  E -->|"/docs"| H["Docs 127.0.0.1:5175"]
  E -->|"everything else"| G["Frontend 127.0.0.1:5174"]
```

One repo (`ojogu/flume`), one pipeline, one VPS (`62.171.156.198`, hostname `vmi3030157`).
The VPS checkout is `/home/ojogu/projects/flume`.

## 2. Environments

|          | Dev (laptop / today's VPS stack) | Prod (target)                         |
| -------- | -------------------------------- | ------------------------------------- |
| Compose  | `docker-compose.yml`             | `compose.prod.yaml` (standalone file) |
| Backend  | `127.0.0.1:5001` (reload, bind mounts) | `127.0.0.1:5001` (image, no mounts) |
| Frontend | `127.0.0.1:5174`                 | `127.0.0.1:5174` (GHCR image)         |
| Docs     | `127.0.0.1:5175`                 | `127.0.0.1:5175`                      |
| Flower   | `:5555`                          | `127.0.0.1:5555`                      |
| Env file | `backend/.env` (gitignored)      | `backend/.env` on the VPS             |
| Database | PostgreSQL via `pgbouncer-net`   | same                                  |
| Broker   | RabbitMQ `queue` container       | same                                  |
| Cache    | Redis `cache` container          | same                                  |

Prod keeps the dev ports so the existing Nginx config does not change.

## 3. Images (GHCR)

Tags per build: `:main` (floating) and `:sha-<full-commit>` (pinned, what prod runs).

- `ghcr.io/ojogu/flume-backend` (context `./backend`; also used by worker, beat, flower, migrate)
- `ghcr.io/ojogu/flume-web` (context `./web`, target `prod`)

VPS pull auth (one-time, classic PAT with `read:packages`):
`echo TOKEN | docker login ghcr.io -u ojogu --password-stdin`.
If this was never run, the first deploy fails at `pull`.

## 4. Branch and PR flow

1. Work on a branch: `git switch -c fix/short-name`. One change per branch.
2. Push and open a PR to `main`.
3. `ci.yml` runs on the PR. It does not build or deploy.
4. Review the diff, confirm the checks are green, merge.
5. The push to `main` triggers `deploy.yml`, which calls `ci.yml` first and only then builds and deploys.

`deploy.yml` reuses `ci.yml` through `workflow_call`, so there is one copy of the checks
(immiro keeps two and has to edit both).

If the repo is on a plan where branch protection is not enforced, a red `ci.yml` does not
block the merge button. `deploy.yml` is the hard gate: a failed check skips build and
deploy, so the server keeps the old version.

## 5. What CI checks

`ci.yml` has three jobs:

1. **`backend-lint`:** `ruff check src/ celery_app/` in `backend/`.
2. **`backend-verify`:** on a throwaway Postgres 16 with dummy settings and no `.env` file:
   - exactly one alembic head. Two heads (two branches each adding a migration) make
     `alembic upgrade head` fail with "multiple heads";
   - the models build a schema on an empty database (`init_db()` runs `create_all`);
   - `alembic stamp head` then `alembic check`: fails if a model change has no migration.
3. **`web`:** `npm ci --legacy-peer-deps` and `npm run build` (`tsc` + `vite build`) in `web/`.

**Known gaps**

- The migration chain cannot be replayed from an empty database. The first revision
  (`a2a650a06036`) alters `api_keys`, which no migration creates, so immiro's
  "upgrade head on empty DB" check cannot work here. The fix is a baseline migration; that
  needs a `stamp` on the production database and has not been done.
- There is no `pytest` step because the repo has no tests. Add one to `backend-verify` when
  the first test lands.
- `init_db()` is not called by the app. `alembic check` is the only thing keeping models and
  migrations in sync, which is why it is a gate.

## 6. What each deploy does (target)

1. `ci` job: `uses: ./.github/workflows/ci.yml`.
2. `build-push`: build backend and web, push `:main` and `:sha-<commit>`.
3. `deploy` (needs repo secrets `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`):
   ```bash
   cd /home/ojogu/projects/flume
   export BACKEND_TAG=sha-<commit> WEB_TAG=sha-<commit>
   # compose file for exactly this commit, into the gitignored .deploy/ folder
   # (the VPS checkout is a working tree, so the job never runs `git pull`)
   git fetch origin main && git show <commit>:compose.prod.yaml > .deploy/compose.prod.yaml
   docker compose -p flume_prod -f .deploy/compose.prod.yaml pull
   # cutover: remove the dev-compose app containers that hold the same ports (no-op after the first deploy)
   docker rm -f flume-backend-1 flume-worker-1 flume-beat-1 flume-flower-1 flume-frontend-1
   # backend waits for the one-shot `migrate` service (alembic upgrade head)
   docker compose -p flume_prod -f .deploy/compose.prod.yaml up -d --no-build backend
   curl -sf http://127.0.0.1:5001/health/ready   # retries 60s, fails the job if down
   # workers run the same image; restart them only after the migration applied
   docker compose -p flume_prod -f .deploy/compose.prod.yaml up -d --no-build worker beat flower frontend
   ```

Expect roughly a minute of downtime on the first deploy, between removing the old backend
and the new one passing readiness. Later deploys replace containers in place.

Flower is published on `127.0.0.1:5555` only (the dev stack exposed it on all interfaces).
Reach it with `ssh -L 5555:127.0.0.1:5555 <vps>`.

**Health gate.** The deploy polls `/health/ready`, not `/health`.

- `/health` (liveness): the process answers. Touches nothing.
- `/health/ready` (readiness): checks the database, Redis, the Celery broker (RabbitMQ) and
  that the database schema is at the code's head migration. Returns `503` if any fail.
  R2 is reported but never causes a `503`.

Because readiness checks the migration head, a deploy whose `migrate` step failed or has not
finished cannot pass the gate. Both endpoints sit at the app root (`/health`), not under
`/v1`, so Nginx does not expose them publicly today.

**Health endpoint details** (code: `backend/src/utils/health.py`, routes in `backend/src/main.py`).

Keep the two separate. Liveness failing means "restart the container"; readiness failing means
"stop sending traffic, but do not restart". If a database blip failed liveness too, the
orchestrator would restart healthy containers and make the outage worse. So point any restart
policy at `/health` and any traffic gate (the deploy script, a load balancer) at `/health/ready`.

`/health/ready` runs all checks in parallel, each with a 2 second timeout, and returns `200`
if the critical ones pass or `503` if any fail. The body shows each check:

```json
{"db": "ok", "redis": "ok", "broker": "fail", "migrations": "ok", "r2": "ok"}
```

| Check | What it does | Gates the `503`? |
| --- | --- | --- |
| `db` | `SELECT 1` | Yes |
| `redis` | `PING` | Yes |
| `broker` | Opens a connection to RabbitMQ (the Celery broker). If it is down, queued jobs do not run | Yes |
| `migrations` | `alembic_version` in the database equals the head revision of the migration files in the image | Yes |
| `r2` | `head_bucket` on the R2 bucket. Shows `skipped` if R2 is not configured | No, report only |

Values other than `ok` are `fail`, `fail: timeout`, `fail: warming up` (migration head not
loaded yet) or `fail: database not stamped` / `fail: schema is not at head`. The real error
is in the backend logs, not in the response.

Deliberately not checked: Azure OCR, Voyage, OpenRouter. A third-party blip would take the app
out of rotation, and probing them costs money. Monitor them separately.

**Startup warm-up.** Parsing the migration files and building the first R2 connection are slow
and blocking. `warm_up()` does both once, in a background thread, started from the lifespan in
`main.py`, so the server starts immediately and no request pays for them. Until it finishes
(normally well under a second), `migrations` reports `fail: warming up`.

**The image must contain the migrations.** The backend `Dockerfile` copies `alembic.ini` and
`migrations/` into the runtime image so the app can read the expected head. If those `COPY`
lines are removed, `migrations` fails on every deploy. A new migration needs a new image, as
any code change does; the expected head always comes from the same build as the code.

## 7. Rollback (no rebuild)

```bash
BACKEND_TAG=sha-<previous-commit> docker compose -p flume_prod -f .deploy/compose.prod.yaml up -d backend worker beat flower
WEB_TAG=sha-<previous-commit> docker compose -p flume_prod -f .deploy/compose.prod.yaml up -d frontend
```

Find SHAs in the repo's Actions run history. Rolling back does not undo a migration; if
the bad deploy ran one, downgrade by hand first (`alembic downgrade <revision>`).

## 8. Secrets inventory

GitHub repo secrets (Settings, Secrets and variables, Actions). GitHub never shows a
secret's value again after it is saved, so this table is the record of what each one holds:

| Secret        | Value / where it comes from                                                  | Used by                   |
| ------------- | ---------------------------------------------------------------------------- | ------------------------- |
| `VPS_HOST`    | `62.171.156.198`                                                             | `deploy` job (SSH target) |
| `VPS_USER`    | `ojogu`                                                                      | `deploy` job (SSH login)  |
| `VPS_SSH_KEY` | Full private key from `~/.ssh/immiro_deploy` on the VPS (ED25519, comment `immiro-ci`, fingerprint `SHA256:N2m7xOiQEJe302QRQzAvF2e9DOAVC9WCBQRk3GXlW2Y`), including the `BEGIN`/`END` lines | `deploy` job (SSH auth)   |

The key is shared with immiro. Its public half is already in the VPS `authorized_keys`, so
nothing changes on the server. To re-set it: `cat ~/.ssh/immiro_deploy` and paste the whole
output. Rotating the key means updating both repos.

Other items:
- VPS files: `~/.docker/config.json` (GHCR token, section 3).
- `backend/.env` is never committed. Provider secrets live only there.
- A PAT used to push `.github/workflows/*` needs the `workflow` scope.

**Part B: Quick reference**

## 9. Cheat sheet

```bash
make deploy                         # pre-cutover manual deploy only; do not use for app services after it
make logs/backend                   # tail backend logs
make migrate-up                     # alembic upgrade head
curl -s http://127.0.0.1:5001/health         # alive? -> {"status":"ok"}
curl -s http://127.0.0.1:5001/health/ready   # ready? 200 with per-check results, 503 if not
docker compose -p flume_prod -f .deploy/compose.prod.yaml config   # dry-render the prod stack
```

## 10. Troubleshooting (symptom, cause, fix)

- Deploy red at `pull`: VPS not logged in to GHCR (section 3), or the tag is not the full
  `sha-` + 40-character commit.
- Deploy red at the health check: read `/health/ready` for the failing check. A schema
  failure means `migrate` did not reach head; check `docker compose ... logs migrate`.
- `/health/ready` shows `"migrations": "fail: database not stamped"`: the database has no
  `alembic_version` row (it was built from the models, not migrated). Run
  `alembic stamp head` once, after confirming the schema really matches.
- `/health/ready` shows `"broker": "fail"` while Redis is fine: the Celery broker is RabbitMQ
  (the `queue` container), not Redis. Check `docker compose ... ps queue` and `CELERY_BROKER_URL`.
- `alembic upgrade head` fails with "multiple heads": two migrations share a parent. Add a
  merge revision (`alembic merge heads`). CI catches this on the PR.
- CI red at "Models match migrations": a model changed without a migration. Run
  `make migrate-gen MESSAGE='...'`, review the file, commit it.
- Push rejected with "workflow scope": the PAT lacks the `workflow` permission (section 8).

## 11. Gotchas

1. Do not remove the `# noqa` or ruff ignores for `F821`/`F403` in the model modules: they are
   SQLAlchemy string forward references and a side-effect import, not mistakes.
2. `init_db()` is a helper only. Do not rely on it to create or change production tables.
3. The web image bakes `VITE_*` values at build time, so a changed API URL needs a rebuild.
4. `yt-dlp` is installed unpinned in the backend image to track extractor fixes, so two
   builds of the same commit can behave differently.

## Error alerts and log rotation

`ops/log_alerts.py` runs on the VPS host, outside Docker. It sends new errors, slow
requests and disk or memory warnings to Jarvis, renames `app.log` daily and deletes logs older than 30 days. It uses the
same secret file as the health checker in `~/product-health`. Cron runs a copy, so switching
branches in this checkout can't change what runs. Install or update it with:

```bash
install -m 700 ops/log_alerts.py ~/product-health/log_alerts.py
```

The crontab line:

```
* * * * * set -a; . $HOME/.config/product-health/env; set +a; /usr/bin/python3 $HOME/product-health/log_alerts.py --logs $HOME/projects/flume/backend/logs --state $HOME/product-health/log_alerts_state.json >$HOME/product-health/log_alerts.log 2>&1
```

Add `--dry-run` to see what it would send. Tests: `python3 -m unittest discover ops`.

## Charts address

`https://metric.ojogulabs.xyz` shows the StatLite charts behind a password. The Nginx config
is `ops/nginx/metric.conf`. Deploys do not install it. Run these once on the VPS, in order,
because the config needs the password file and the certificate to exist:

```bash
sudo htpasswd -cB /etc/nginx/statlite.htpasswd ojogu
sudo chown root:nginx /etc/nginx/statlite.htpasswd
sudo chmod 640 /etc/nginx/statlite.htpasswd
sudo certbot certonly --nginx -d metric.ojogulabs.xyz --deploy-hook "systemctl reload nginx"
sudo install -m 644 ops/nginx/metric.conf /etc/nginx/conf.d/metric.conf
sudo nginx -t && sudo systemctl reload nginx
```

- Use a long, random password. Each address can keep trying about one guess a second.
- To change the password, run the first line again without `-c`. No reload is needed.
- After editing the config, run only the last two lines.
- If `nginx -t` fails, nothing has been reloaded and the other sites keep running. Remove
  `/etc/nginx/conf.d/metric.conf` until it is fixed.
