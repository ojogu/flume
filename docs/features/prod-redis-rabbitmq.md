# Redis and RabbitMQ in the prod stack

Branch `fix/prod-redis-rabbitmq` (commit `33dab34`), merged in PR #20 and deployed on 2026-12-31.

### 0. Baseline
No baseline was recorded at the start. Read from `docker inspect` on 2026-12-30:
1. **Outage after the reboot:** `flume-cache-1` and `flume-queue-1` stopped at 2026-12-29 17:49 UTC and were next started at 2026-12-30 09:37 UTC, about **15 h 48 min** later. **Measured.**
2. **Cause:** they ran from the dev `docker-compose.yml`, where `cache` and `queue` have no `restart:` policy. I set `unless-stopped` on them by hand when I brought them back.

### 1. Problem
Redis and RabbitMQ ran from the dev Compose project, not the prod one, so the prod restart policies didn't cover them. After the reboot they stayed down for about 16 hours, and no jobs were processed in that time.

### 2. What I built
Redis and RabbitMQ now run in the prod stack with `restart: unless-stopped` and health checks. The deploy moves them across once, safely.
1. The deploy refuses to continue if RabbitMQ holds any messages, so no queued job is lost.
2. It saves Redis to disk, creates the new prod containers, copies the data file across, then removes the old containers. The old volumes are kept.
3. The backend waits until Redis and RabbitMQ are healthy before it starts.

### 3. Business value
1. A reboot no longer stops job processing until someone notices.
2. Users stay signed in through the move, and revoked tokens stay blocked.
3. The RabbitMQ admin page is now loopback only, where before it was published on every interface.

### 4. Metrics
| | Before | After | Source |
|---|---|---|---|
| Downtime after a reboot | ~15 h 48 min | **Not measured** | Before: `docker inspect`. After: time a test reboot, or a Docker daemon restart |
| Redis gap during the move | n/a | about 2 s | `docker inspect flume_prod-cache-1`: created 08:07:20.9, started 08:07:23.1 UTC. The old container was removed between the two. **Measured** |
| RabbitMQ gap during the move | n/a | under 30 s | New queue created 08:07:20.9 UTC. The deploy waits for it to be healthy, and the backend was created at 08:07:50.5. **Measured** (upper bound) |
| Redis data carried over | n/a | 6 keys in the new Redis | `redis-cli dbsize` after the move. **Measured**. The count before was not recorded |
| Whole deploy, including the move | n/a | 2 min 52 s | GitHub Actions deploy job, 08:06:16 to 08:09:08 UTC, 2026-12-31. **Measured** |
| Prod health after the move | n/a | all ok | `/health/ready`: db, redis, broker, migrations, r2. **Measured** |

### 5. Decisions and trade-offs
1. **Copy Redis data, but require RabbitMQ to be empty.** Redis holds sessions and revoked tokens, which must survive. RabbitMQ data is tied to the node's hostname, so I drain it instead. The deploy can fail and need a re-run.
2. **Keep the names `cache` and `queue`.** No app config change. The old containers must be removed first, so the move happens inside the deploy.
3. **Keep the old volumes.** I can roll back. They use disk until removed by hand.

### 6. What broke or what I would change
The reboot showed that half of production lived in the dev project with no restart policy. I now check restart policies for every prod container, not just the app.

### 7. XYZ summary
I moved Redis and RabbitMQ into the prod stack with restart policies and a one-time migration that keeps their data safe, after a reboot left them down and stopped job processing for about 16 hours. The move itself cost about 2 s of Redis and under 30 s of RabbitMQ downtime. Recovery time after a reboot is not measured yet.

### Hard interview questions
1. *Why not copy RabbitMQ's data too?* It is tied to the node's hostname; draining is simpler and loses nothing.
2. *What if a job arrives between the check and the removal?* A message published in that window would be lost; stop producers first to close it.
3. *How do you roll back?* The old volumes are kept: recreate the dev containers on them and remove the prod ones.
