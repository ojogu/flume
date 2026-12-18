# Postmortem — A signed-in user's first web job failed with "'web' is a reserved key name"

## Incident Summary

| Field | Detail |
|---|---|
| **Date** | 2026-08-22 (introduced) to 2026-12-18 (fixed) |
| **Duration** | About 4 months; first seen in the logs on Aug 25, found on Dec 9 |
| **Severity** | Medium |
| **Status** | Resolved |

**One-line summary:** Submitting a job from the website while signed in failed with `'web' is a reserved key name` for any account that did not already have a hidden `web` API key, because the code that creates that key was blocked by the rule that stops users from naming a key `web`.

---

## Timeline

Times are UTC. Log times come from `backend/logs/app.log`; merge times come from git (converted from +01:00).

| Time | Event |
|---|---|
| Aug 22 | Commit `a52be6f` adds JWT job creation for signed-in web users. It adds `get_or_create_web_key`, which calls `create_key(name="web")`, and in the same commit adds the check in `create_key` that rejects the name `web`. The bug exists from this commit. |
| Aug 25 16:03, 16:03 | First failures in the log: two `POST /internal/jobs` requests, 15 seconds apart. |
| Aug 30 17:32 | One more failure. |
| Nov 27 04:18–04:19 | Five failures within about 50 seconds. |
| Dec 4 22:55 | One failure. |
| Dec 5 19:01:28, 19:01:49 | Two failures, 21 seconds apart. |
| Dec 9 | Found by accident while reading the logs for an unrelated failed TikTok download. Cause identified by reading the code. |
| Dec 9–16 | Design discussed: give jobs and uploads a direct `user_id` owner so web jobs need no key. Rolled out in stages. Migration `f4a7c1d92b3e` and the backfill script written and tested on a throwaway Postgres. |
| Dec 18 03:56–04:00 | PRs #5 (schema) and #6 (write `user_id` on new rows) merged. |
| Dec 18 04:08 | PR #7 merged: signed-in web jobs are owned by `user_id` alone, with no API key. **This is the fix.** The dashboard queries now filter on `user_id` (same set of changes). |
| Dec 18 04:18 | Fix committed for a gap in the production image: the Dockerfile's runtime stage copied a fixed list of folders and `scripts/` was not on it, so the backfill script was not in the image. Merged as PR #8 at 04:20. |
| Dec 18 about 05:30 (owner's local time, probably +01:00, so about 04:30 UTC) | Owner deployed and ran the backfill: all 193 rows across `jobs` and `uploads` now have `user_id`; none skipped or failed; a second dry run found nothing left to fill. |
| Dec 18 04:35 | PR #9 merged: migration `a9c3e5b7d1f2` makes `user_id` NOT NULL. |
| Dec 18 about 05:40 (owner's local time, probably about 04:40 UTC) | Owner deployed the NOT NULL migration, five minutes after PR #9 merged. |

---

## Impact

- 11 failed `POST /internal/jobs` requests are in the log across 5 days (Aug 25, Aug 30, Nov 27, Dec 4, Dec 5). Several were retries within a minute, so this is likely fewer than 11 separate attempts. The log has no user ID on these lines, so the number of affected users is **not known**.
- Each failure was the user's first web job on an account with no `web` key. No job was created and no quota was used.
- No data loss. Accounts that already had a `web` key never hit the error.
- The log line was `Database session error: 'web' is a reserved key name` followed by `Exception occurred: request_id=unknown, path=/internal/jobs`. It pointed at a naming rule, not at the cause, and nothing alerted on it.

---

## Root Cause

1. Jobs belong to an API key (`Job.api_key_id`). Signed-in web users have no key, only a login token, so each needed an owner.
2. The code solved this by creating one hidden API key named `web` per user, on their first web job (`get_or_create_web_key`, `backend/src/service/api.py`). It did so by calling the same `create_key` that the "create API key" button uses.
3. `create_key` rejects the name `web`, so users cannot create a key that collides with the system one.
4. The system's own call used the name `web`, so on the first job it hit that rule and raised `BadRequest`. The two changes were written in the same commit and were never run together for a user with no key.

This was found by reading the code and the log. It was **not reproduced** against the old code. After the fix, a test through the real app confirmed that a brand-new user's first web job succeeds.

### Contributing causes

- **A workaround for a modelling gap.** Giving every web user a hidden key only existed because jobs, uploads and quotas were owned by a key and not by a user.
- **No automated tests.** The backend has no test directory, so no test exercised "a user with no `web` key submits a job".
- **Weak log line.** It showed the rule's message with `request_id=unknown` and no user ID, so it was hard to tell how many users were affected or whether it repeated.
- **No alerting.** Nothing reported repeated failures of one endpoint.

### Open question

It is not known how any user ever had a `web` key, since the code could not create one. Possible explanations are keys created before the rule existed or by hand. A read-only query (`select user_id, created_at from api_keys where name = 'web' order by created_at`) against the commit date of Aug 22 would show it.

---

## What Went Well

- The logs had every occurrence with its route and timestamp, which gave the date range and the retry pattern.
- The fix removed the cause instead of working around it. It took a staged rollout in which every stage could ship alone: add nullable `user_id`, write it, read it, stop using the key, make it required.
- The backfill had a dry run by default, verified its own results, and was safe to re-run. It was tested on a throwaway database with a failure case.
- Testing the fix through the real app caught two further problems before release. A lookup by a null key id would have matched every key-less job (SQL turns `== None` into `IS NULL`), and the create response class required an `api_key_id`, so the web route would have created the job and then returned a 500.
- Old jobs kept their output paths, because the shared path builder uses the key id whenever a job has one.

---

## What Went Wrong

- The bug sat for about 4 months and was found by accident.
- The production Docker image did not include `scripts/`, so the backfill script could not have run there until PR #8. How and when this was noticed is not recorded.
- **Near miss:** during testing of the NOT NULL migration, a command ran `alembic upgrade` without `DATABASE_URL` pointing at the throwaway database, so it would have used the project's `.env`. The tooling blocked it before it ran. Nothing was changed. Earlier test commands had set the variable inline; this one did not.

---

## Action Items

| Action | Owner | Priority | Status |
|---|---|---|---|
| Own signed-in web jobs by `user_id`; stop creating the hidden `web` key | Unassigned | High | Done (PR #7) |
| Add `user_id` to jobs and uploads, write it on new rows, read dashboard queries by it | Unassigned | High | Done (PRs #5, #6, #7) |
| Backfill `user_id` on existing rows (193 rows) | Unassigned | High | Done (owner ran it; second dry run found nothing left) |
| Make `user_id` NOT NULL on jobs and uploads | Unassigned | Medium | Done (PR #9; deployed per owner) |
| Include `scripts/` in the production Docker image | Unassigned | Medium | Done (PR #8) |
| Confirm on production: create a web job, an API job and a playlist job after the NOT NULL migration | Unassigned | High | Done (owner confirmed all work) |
| Run the read-only query above to find how existing users got a `web` key | Unassigned | Low | Open |
| Add the first backend test: a signed-in user with no keys creates a web job | Unassigned | Medium | Open (needs a test setup first) |
| Log `user_id` on request-failure lines so affected users can be counted | Unassigned | Medium | Open |
| Alert on repeated failures of `POST /internal/jobs` | Unassigned | Low | Open |
| Update stale comments that still say web jobs live under a `web` key (`backend/src/service/upload.py`, `web/src/lib/web.ts`, `backend/src/service/api.py`) and document the ownership model in `docs/` | Unassigned | Low | Done (comments fixed; ownership section added to `docs/architecture.md`) |
| Make migration test commands set `DATABASE_URL` explicitly, or refuse to run without it | Unassigned | Medium | Open |

---

## Lessons Learned

- A rule written to protect users from a mistake can block the system's own code path. When adding a guard, search for internal callers that would trip it.
- When the code needs a record only to satisfy a constraint (a hidden key just to own jobs), the constraint is usually wrong. Fix the model, not the symptom.
- Two changes that depend on each other should be exercised together before release, with an empty state: a user with no key.
- Test a change against the real routes, not only the units. The response class and the null key lookup were only found that way.
- Run a migration check only with the database URL set explicitly. A missing variable should fail closed.
- Include every folder a backfill needs in the image before the day it must run.

---

*Postmortems are blameless. The goal is to understand what happened, not to assign fault. See [docs-info.md](../docs-info.md) for the full documentation guide.*
