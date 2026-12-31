# Postmortem — Deploys failed while pulling the backend image

## Incident Summary

| Field | Detail |
|---|---|
| **Date** | 2026-12-18 (first failure), 2026-12-28 and 2026-12-31 (repeats) |
| **Duration** | Each failure delayed a release until the next merge or a manual deploy |
| **Severity** | Low: production stayed up on the previous version every time |
| **Status** | Pull retry written (`ci/retry-image-pull`); image size and build cache fixes open |

**One-line summary:** The deploy step on the VPS failed while downloading the new backend image from GHCR, because the connection was reset partway through. The image is about 465 MB compressed, and because CI builds without a cache, almost all of it is downloaded again on every deploy.

---

## Timeline

Times are UTC, from the GitHub Actions API, except where noted.

| Time | Event |
|---|---|
| Dec 18 04:09 | Deploy for PR #7 (`d82e9a5`) fails at the pull. The disk was 93% full that day; `docker builder prune` freed 9.8 GB (session notes). |
| Dec 18 14:56 | Deploy for PR #13 (`5f3abe0`) fails at the pull after 19 s with 21 GB free, then is deployed by hand (session notes). The run now shows as successful. |
| Dec 28 11:41 | Deploy for PR #16 (`6a5a2fd`) fails at the pull. Only the web image reached the server. |
| Dec 28 11:43 | Run for PR #17 (`78eef4e`) cancelled, replaced by a newer run. Deploy for PR #18 (`503bc79`) fails. |
| Dec 28 11:44 | Deploy for PR #19 (`af0e5e0`) succeeds and ships all four PRs. |
| Dec 31 08:04 | Deploy for PR #20 (`52ae7d5`) succeeds. |
| Dec 31 08:36:49 | Deploy for PR #21 (`2341dfd`) starts. |
| Dec 31 08:37:03 | It fails: `read tcp [2a02:c207:...]:35168->[2606:50c0:8001::154]:443: read: connection reset by peer`. Web pulled, backend did not. |
| Dec 31 08:39:36 | Build for PR #22 (`396f2a0`) fails on GitHub's side while pushing: `blob unknown to registry`. Deploy skipped. Production stays on `52ae7d5`. |
| Dec 31 | Pulling the `2341dfd` backend image by hand on the VPS works first time. Eight test downloads of its 291 MB layer, four over IPv6 and four over IPv4, all complete with no reset. |
| Dec 31 | Retry around the pull written and tested with a simulated failure (`5bc4d92`). |

---

## Impact

- **Releases delayed, not lost.** Four merges did not reach production on their own deploy. Each was shipped by a later deploy or by hand.
- **No downtime.** The pull runs before anything is stopped, so a failed pull leaves the running version untouched.
- **StatLite's API charts** (PR #21) were not live on Dec 31 because of the failure.
- **Time spent:** each failure needed someone to notice it, check production and decide how to deploy.

---

## Root Cause

1. The deploy step runs `docker compose pull` on the VPS. It downloads the backend image from GitHub's package host (`pkg-containers.githubusercontent.com`) over IPv6 when it can.
2. The connection is sometimes reset partway through a download. `docker compose pull` then fails, and `set -eo pipefail` fails the deploy. There was no retry.
3. The backend image is large, so each pull is exposed for longer. It is 465 MB compressed (1.99 GB on disk). The biggest layers:

| Layer | Compressed | On disk | Contents |
|---|---|---|---|
| `apt-get install unzip curl ffmpeg` + Deno | 291 MB | 793 MB | ffmpeg and every package it recommends (576 MB in `/usr/lib/x86_64-linux-gnu`), Deno (92 MB), apt lists left behind (21 MB) |
| Python `site-packages` | 121 MB | 551 MB | Largest: `googleapiclient` 96 MB, `litellm` 63 MB, `google` 31 MB, `botocore` 28 MB, `twilio` 24 MB, `phonenumbers` 23 MB |

4. **Almost the whole image is downloaded on every deploy.** Comparing the `52ae7d5` and `2341dfd` images, only the first 4 layers (the base Python image) are shared. Every layer from the ffmpeg install onwards is different, even though the Dockerfile above that point did not change. `build-push-action` in `deploy.yml` has no `cache-from` or `cache-to`, so each CI build starts from nothing and produces new layers. A one-line code change costs a ~430 MB download.
5. The web image is small, so it finishes before a reset happens. That is why the web image always reached the server and the backend image did not.

Which network hop resets the connection is **not known**. The test downloads did not reproduce it, and IPv6 was no worse than IPv4 in them.

### Contributing causes

- **No build cache in CI**, so unchanged layers are rebuilt and re-downloaded (point 4).
- **No retry** around the pull.
- **ffmpeg installed with recommended packages**, and apt lists not removed.
- **Python packages that nothing imports:** `google-api-python-client`, `twilio` and `phonenumbers` are in `pyproject.toml`, but no file in `src/` or `celery_app/` imports them. Together about 143 MB on disk.
- **The failed step's log needs a GitHub login**, and the VPS keeps no record of failed pulls, so the error text came late.
- **A separate GHCR failure on the same day** (`blob unknown to registry` during the push for PR #22) made it look like one bigger problem. It is a registry-side error on the build machine, fixed by re-running the job.

---

## What Went Well

- Production never went down: the pull happens before any container is replaced.
- A later deploy or a manual deploy always recovered.
- The error text, once copied from GitHub, pointed straight at the network.
- The retry was tested against the three cases that matter (works, fails then works, always fails) before it was pushed.

---

## What Went Wrong

- The same failure happened five times over two weeks before it was fixed.
- The first failures were blamed on disk space or left unexplained, because the error text was not read.
- Nobody noticed that every deploy re-downloads the whole image.
- Merging several PRs within minutes made each failure harder to tell apart.

---

## Action Items

| Action | Owner | Priority | Status |
|---|---|---|---|
| Retry `docker compose pull` up to 3 times, 15 s apart (`deploy.yml`) | Unassigned | High | Done in code (`5bc4d92`); not merged |
| Add a build cache to `build-push-action` (`cache-from: type=gha`, `cache-to: type=gha,mode=max`), so unchanged layers keep the same digest and are not re-downloaded | Unassigned | High | Open |
| Check that yt-dlp still updates when the dependency layer is cached (the Dockerfile relies on `CACHEBUST` and `-U yt-dlp`) | Unassigned | High | Open, goes with the cache change |
| Install ffmpeg with `--no-install-recommends` and remove `/var/lib/apt/lists` in the same layer; check that ffmpeg still has the codecs we use | Unassigned | Medium | Open |
| Remove `google-api-python-client`, `twilio` and `phonenumbers` if nothing needs them (check `scripts/` and planned features first) | Unassigned | Medium | Open |
| Record the compressed image size after each change, to see the effect | Unassigned | Low | Open |
| Force IPv4 for image pulls, only if resets continue after the retry | Unassigned | Low | Open |
| Retry failed GHCR pushes, or document "Re-run failed jobs" for `blob unknown to registry` | Unassigned | Low | Open |

---

## Lessons Learned

- Read the failed step's error text before guessing. Disk space was blamed for a network problem.
- A retry hides the symptom. The size of each download is the real exposure, and the build cache is the cheapest way to cut it.
- Check what a deploy actually downloads. "Only the code changed" is not true if the layers below it are rebuilt every time.
- A large image hurts every deploy, not just the slow ones: download time, disk, and the chance of a reset.

---

*Postmortems are blameless. The goal is to understand what happened, not to assign fault. See [docs/README.md](../README.md) for the full documentation guide.*
