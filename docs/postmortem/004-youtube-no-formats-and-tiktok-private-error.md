# Postmortem — YouTube downloads returned no formats, and a private TikTok post gave a generic error

## Incident Summary

| Field | Detail |
|---|---|
| **Date** | 2026-12-12 and 2026-12-13 (YouTube failures); 2026-12-05 (TikTok failures); investigated 2026-12-18 |
| **Duration** | Intermittent. No start time can be given for the YouTube problem (see Root Cause). |
| **Severity** | Low to Medium |
| **Status** | Fix written and partly tested; **not deployed**. One infrastructure change (the PO-token server) is live. |

**One-line summary:** Two YouTube jobs failed with "Requested format is not available" because YouTube stopped serving downloadable streams to the `web_safari` client we used as the fallback, and two TikTok jobs failed with an unhelpful "Processing failed" because the post was private.

---

## Timeline

Times are UTC, from `backend/logs/app.log`, except where noted.

| Time | Event |
|---|---|
| Oct 29 | `learn.md` is written. It records the PO-token server at `1.3.1` and the plugin at `2.0.2`, notes the mismatch as a "plausible future failure", and says downloads work. |
| Nov 23 | The `pot-provider` container is created from `brainicism/bgutil-ytdlp-pot-provider:latest`. It is never re-pulled afterwards. |
| Dec 2 | Last day in the logs where a download completed through `web_safari`. |
| Dec 5 19:02, 19:03 | Two jobs for the same TikTok video (`7713354635095903496`) fail with `You do not have permission to view this post`. The user sees only "Processing failed". |
| Dec 12 12:02:57 | Job `a98d2d6e` (YouTube) starts on `android_vr`. |
| Dec 12 12:03:12 | `android_vr` gets `HTTP Error 403`. The fallback to `web_safari` fires as designed. |
| Dec 12 12:03:18 | `web_safari` fails with `Requested format is not available`. The job fails ("Download failed"). |
| Dec 13 17:45 | Job `4f5a5d16` (another YouTube link) fails the same way. |
| Dec 18 | Log review finds both. Investigation starts. |
| Dec 18 | Reproduced inside the worker (listing formats only, nothing downloaded): `web_safari` returns no formats for any video tried, including a plain public one. |
| Dec 18 | Version mismatch found: plugin `2.0.2`, server `1.3.1`. The plugin refuses to use a server with a different major version. |
| Dec 18 | `docker-compose.yml` pins the server to `2.0.2`; only `flume-pot-provider-1` is recreated. Warnings stop, tokens flow, **`web_safari` still returns nothing**. |
| Dec 18 | Verbose output gives the real reason: `YouTube is forcing SABR streaming for this client`. Other clients are compared. `web_embedded` returns real streams up to 1080p. |
| Dec 18 | Code changes written (new client order, clearer TikTok error, visible yt-dlp warnings, per-site cookies). A test download is started against a 7-hour video and stopped by hand (see What Went Wrong). |

---

## Impact

- **Two failed YouTube jobs** (`a98d2d6e`, `4f5a5d16`) and **two failed TikTok jobs** (`f9c28d35`, `da0d0d01`), all from web users. They saw "Download failed" or "Processing failed" with no reason.
- **Unknown extent for YouTube.** Only two failures were logged, and `android_vr` completed downloads on most days from Oct 31 to Dec 14, including one on Dec 12. So the fallback was failing, but the first door usually worked. Failures happen when `android_vr` is blocked (403) *and* the fallback has nothing, which is hit-and-miss. We do not know how many users hit it without a log line, and we cannot say when it began. YouTube may have moved `web_safari` to SABR-only at any point after Dec 2.
- **Quality, not just failures.** `android_vr` returns only 360p right now. Jobs that "succeed" through it are low quality, and nothing logs that.
- No data loss. Failed jobs still count toward the monthly limit.

---

## Root Cause

### YouTube

1. YouTube now serves the `web_safari` client by **SABR streaming**, a protocol yt-dlp cannot download. yt-dlp reports `Some web_safari client https formats have been skipped as they are missing a URL` (yt-dlp issue #12482). The client returns only storyboard thumbnails.
2. With no real streams, the format string `bestvideo+bestaudio/best` has nothing to choose from, however wide it is. The `/best` at the end only picks among formats the client returned. The error text, "Requested format is not available", looks like a format-string problem and points the wrong way.
3. `android_vr` was the first door. When it was blocked (403 from our datacenter IP) the code fell back to `web_safari`, which now fails every time. So a block on the first door became a job failure.

### What turned out to be a bystander (real, but not the cause)

The PO-token server was on `1.3.1` and the plugin on `2.0.2`. The plugin checks the server's version and **refuses** on a major mismatch (`getpot_bgutil.py:84-87`), so no token was fetched. That is a real defect, now fixed. It did not cause these failures: after the fix, tokens flow and `web_safari` still returns nothing. The Oct 29 doc recorded the same mismatched pair as working.

### Contributing causes

- **Hidden warnings.** `no_warnings: True` suppressed the mismatch warning and the SABR warning. The log held only the final, misleading error.
- **Unpinned server image.** `:latest` was pulled once on Nov 23 and never updated, while the plugin in the worker image moves with every rebuild (`pip install -U`). Nothing keeps the two together.
- **A fallback that only triggered on blocks.** It moved from `android_vr` to `web_safari` only on 403 or bot-gate errors, and never because the first door returned low quality.
- **Stale assumptions in the code and docs.** A code comment said `web_safari` is "max 480p" and `android_vr` needs "no PO token". The docs called the 403 on `android_vr` "expected every time". All of this was out of date or wrong.

### TikTok

The post was private or restricted, and yt-dlp said so (`You do not have permission to view this post`). Our failure handlers stored a fixed string ("Processing failed" / "Download failed") and discarded that reason. Cookies cannot fix a truly private post; they only help when the account that exported them is allowed to see it. A `tiktok.txt` cookie file was added later, but the code only ever read `cookies.txt`, so it would have been ignored.

---

## What We Assumed, and What We Got Wrong

| Assumption | Reality |
|---|---|
| "The fallback is meant to accept any format, so it should not fail." | It does. The failure was upstream of format selection: the client returned no formats at all. |
| "The failure is a PO-token problem, caused by the plugin/server version skew." (my leading explanation, stated first as the cause, later softened to "leading explanation") | The skew was real, but fixing it changed nothing. The cause was SABR. I presented a plausible story too confidently before testing it. |
| "`android_vr` always 403s here" (docs) | It completed downloads on most days from Oct 31 to Dec 14. |
| "`web_safari` is capped at 480p" (code comment, since corrected in the docs to 1080p on Oct 29) | It is now not usable at all. |
| "Cookies in the backend dir will cover TikTok." | The `cookies.txt` I inspected on Dec 18 had only anonymous TikTok cookies (no `sessionid`); what it held on Dec 5 is unknown, since the file changed on Dec 14. The new `tiktok.txt` is not read by the code without a change. In any case the post was private, which no cookie fixes. |
| "A real download test on the failing video is a good check." | That video is 7 hours 4 minutes (about 3.7 GB at 480p, over our 2 GB limit). See below. |

---

## What Went Well

- The fallback itself worked exactly as designed. The log made the sequence easy to reconstruct once we looked.
- Reproducing read-only (listing formats, no download) separated the PO-token theory from the real cause quickly, and the verbose log named SABR directly.
- The PO-token fix was small and safe: one container, no volumes touched.
- `learn.md` already contained the version-skew note, which made the first hypothesis cheap to test.

---

## What Went Wrong

- **Late detection.** The failures were found by a manual log review six and five days later. Nothing alerted on `Download failed`, and the reason was only visible in worker logs.
- **We reported a hypothesis as the cause.** The version mismatch was a good lead, but it was presented as the answer before it was tested, and the first fix did not work.
- **A careless test.** I started a real download of the 12-12 video without checking its length or size. It is 7 hours long and would have exceeded our limit. The run reached about 107 MB through the proxy before I stopped it by hand. That bandwidth is spent, and it may be metered. The right order was: list metadata first, pick a short public video, check the size, then download.
- **Credentials in the transcript.** An environment dump printed the proxy URL, including its password, into the working session. The password was left as it is by decision.
- **Generic user errors.** Users could not tell a private post from an outage.
- **Documentation drift.** Code comments and `learn.md` carried claims that were false by the time of the failure.

---

## The Fix

Written in code and not yet deployed unless noted.

| Change | Where | Status |
|---|---|---|
| Pin the PO-token server to `2.0.2` (was `:latest`) and recreate that container | `docker-compose.yml` | **Live** (container recreated Dec 18); the compose edit is uncommitted |
| Replace `web_safari` with `web_embedded`, and put it **first**: order is `web_embedded`, then `android_vr`. Fall through on any failure, except expected ones | `src/service/downloader.py` (`_YOUTUBE_CLIENTS`, `should_try_next_client`), `celery_app/download.py` (clip path) | Written, lint passes, **not deployed** |
| Show yt-dlp's warnings in `app.log` instead of hiding them | `_YdlLogger` in `downloader.py` | Written, **not deployed** |
| On a failed download, log which formats the client actually offered | `log_format_diagnostics` | Written; ran in the worker against the failing video and correctly showed `4 formats offered [sb3:mhtml ...]` (storyboards only) |
| Clear message for private TikTok posts: "This post is private or restricted, so it can't be downloaded. Only public posts are supported." | `classify_download_error`, used by `orchestrator.py` and `download.py` | Written; verified in the worker against the real failing post; **not deployed** |
| Use `tiktok.txt` for TikTok links and `cookies.txt` for everything else | `_cookie_file_for`, `config.ytdlp_tiktok_cookie_file` | Written; confirmed it selects the right file; **not deployed** |

### What is *not* proven

- **Tested 2026-12-18 on a short public video** (`jNQXAC9IVRw`, 19 s, size and length checked first, about 0.6 MB):
  - Through the real `download()` path, `web_embedded` **completed** (`input.mp4`, 629,172 bytes, 320x240, about 16 s). That video only exists at 240p, so this proves the path works, **not** the 1080p claim.
  - Forcing `android_vr` alone **failed with `HTTP 403: Forbidden`** on the actual media fetch, even though its format listing looked fine. So the fallback door is currently not dependable from this server: if `web_embedded` fails for a video, `android_vr` will probably fail too.
  - Earlier, `web_embedded` also warned that some formats were skipped for the same SABR reason, so it is only partly affected and may degrade further.
- `web_embedded` only plays videos whose owner allows embedding. Embed-blocked and age-restricted videos are untested; `android_vr` (360p) is the fallback for them.
- The end-to-end test with a short, size-checked video is still to do.

---

## Follow-up investigation: the second door (2026-12-18, after deploy)

The new code (PR #11) is deployed. Question: why does `android_vr` return 403, and can it be a dependable backup? All tests used a 19-second, 0.6 MB video or format listings only; no large downloads.

**Other clients, tried with real tiny downloads (proxy, cookies, PO tokens on):**

| Client | Result |
|---|---|
| `web_embedded` | Works (629 KB) |
| `android_vr` | `403 Forbidden` on the media fetch |
| `mweb`, `tv`, `tv_simply`, `ios`, `android`, `android_creator`, `tv_embedded` | "Sign in to confirm you're not a bot" |
| `web_creator` | "Please sign in" |
| `web_music` | "Video unavailable" |

`android_vr` without cookies or without the proxy hits the bot gate, so both are needed.

**Why `android_vr` 403s:** yt-dlp prints "https formats require a GVS PO Token which was not provided". The token server is configured and running, but yt-dlp **does not ask it for an `android_vr` token** (even with `fetch_pot=always`), so the download link is refused.

**A fix that worked in testing:** asking our own PO-token server for a token bound to the video ID (`POST /get_pot`) and passing it to yt-dlp as `po_token=android_vr.gvs+<token>`:
- A real download of the short video **succeeded**, fetching separate video and audio streams and merging them.
- Format listings for three longer videos (including both that failed on 12-12 and 12-13) now show **up to 2160p** over plain `https`, instead of 360p.

**Token cost [observed]:** the token server answers in about 0.01-0.02 s, each call returns a different token, and the token expires about 6 hours after it is issued (`expiresAt`). So fetching one per download is cheap; it needs one extra local call per attempt, with no caching required.

**Door status in production (as of 2026-12-18, after PR #11 and #12 deployed; no real job has run through the new code yet, so all of this comes from hand tests in the worker):**

| Door | Role in deployed code | Status |
|---|---|---|
| `web_embedded` | First | Works in tests (19 s video). Only for videos that allow embedding. Partly hit by the same SABR change. |
| `android_vr` | Second | **Fails** (403) because yt-dlp doesn't request its token. Would work with the manual token fix above (not in code). |
| `web_safari` | Removed | Returns no formats (SABR-only). Failed the 12-12 and 12-13 jobs. |
| `mweb`, `tv`, `tv_simply`, `ios`, `android`, `android_creator`, `tv_embedded` | Never in code | Tested: "sign in to confirm you're not a bot" |
| `web_creator` | Never in code | Tested: "Please sign in" |
| `web_music` | Never in code | Tested: "Video unavailable" |
| `web` | Never in code | Tested: no formats |

**Implemented and tested (branch `fix/android-vr-po-token`, not yet deployed):** `fetch_gvs_po_token()` in `downloader.py` asks the token server for a token per YouTube attempt and passes it to `android_vr`. If the server is down it logs a warning and carries on without a token. Tested in the worker against a 7-second video (size checked first, about 1-2 MB at 720p): **with the token, `android_vr` downloaded a 1280x720 file (1,093,590 bytes); with the token fetch disabled (the old behaviour), the same call failed with 403.** The order of the doors was not changed.

**Not yet proven:** a real download at high resolution (only the 240p source was downloaded); how long a token stays valid and whether video-ID binding is always accepted; whether this keeps working as YouTube changes. It is a manual workaround for something yt-dlp normally does itself, so it should be monitored.

### Correction after a real embed-blocked job (2026-12-18, 15:26 UTC): the `android_vr` token fix is incomplete

The statement above that the token makes `android_vr` "a dependable second door" rested on two short clips and was **overstated**.

**What happened [observed in `app.log`]:** a web job for `ykb3FtAqDuU` (embedding disabled by the owner) failed. `web_embedded` failed first with "Playback on other websites has been disabled by the video owner" (expected). The fallback to `android_vr` fired, a token was fetched, and the download still failed with `HTTP 403` (job `fc569072`). The new failure diagnostics worked and showed 12 formats offered, including 1080p.

**Follow-up tests (audio-only or tiny downloads, each under 20 MB), `android_vr` with a token bound to the video ID:**

| Video | Result |
|---|---|
| `jNQXAC9IVRw` (19 s), `DMOQPaLbUvs` (7 s clip) | Works |
| `ykb3FtAqDuU` (embed-blocked, 133 s), every format incl. audio-only | 403 |
| `psuRGfAaju4`, `dQw4w9WgXcQ` (embeddable music videos) | 403 |
| `xayTebKKGDY` (age-restricted trailer) | "Requested format is not available" |

So the 403 is **not specific to embed-blocked videos**; it hit ordinary music videos too. Both URLs carry a token, so a missing token is not the difference.

**Token tied to a session (visitor data) instead of the video ID:** `ykb3FtAqDuU` then **downloaded** (2.1 MB audio), `dQw4w9WgXcQ` still returned 403, and `psuRGfAaju4` hit the bot check. Mixed and not understood.

**Pattern found (audio-only downloads, token tied to the video ID, repeated runs gave identical results, so it is not random):**

| Video length | Result |
|---|---|
| 7 s to 61 s (9 videos tried) | All download |
| 76 s to 232 s (8 videos tried, including the embed-blocked one) | All fail with 403 |

So there is a sharp cut-off between about 61 s and 76 s. **Ruled out:** download chunk size (512 KB and "no chunking" both still 403); randomness; the format (even audio-only fails); embed status. **Not yet explained:** why length matters. Tokens tied to a session instead of the video ID did not help (they mostly hit the bot check, and heavy testing may have made the proxy IP look worse, so further testing should be limited).

**Current status:** the second door works only for videos under about a minute. For anything longer it fails, so for most real jobs `web_embedded` is the only working door. Only `web_embedded` is dependable, and it cannot play embed-blocked videos. Age-restricted videos also fail on `android_vr` ("Sign in to confirm your age" with our cookies, which may not be age-verified; unconfirmed).

---

## Action Items

| Action | Owner | Priority | Status |
|---|---|---|---|
| Run an end-to-end download through `web_embedded` on a short public video, checking its length and size first | Ojogu | High | Done (works, 240p source) |
| Test `web_embedded` on a video that really has 720p/1080p (short one, size checked) to confirm the quality claim | Ojogu | High | Open |
| Make `android_vr` a dependable second door | Ojogu | High | Deployed but **incomplete**: works only for videos under about 60 s (see correction). Cause not found |
| Rebuild the worker image so `yt-dlp-ejs` is `0.9.0` (yt-dlp `2026.12.12` requires it; image has `0.8.0` because a cached dependency layer was reused). Tested in a temp folder on 2026-12-18: **does not fix the long-video 403**, but the mismatch is real | Ojogu | Low | Open |
| Clear user messages for embed-blocked and age-restricted videos, without stopping the fallback | Ojogu | Medium | Written on branch `fix/clear-youtube-errors`, tested locally; needs commit and deploy |
| Decide whether `android_vr` (with token, up to 2160p listed) should become the first door, ahead of `web_embedded` | Ojogu | High | Open |
| Commit and deploy the code changes, then restart the worker (it does not hot-reload) | Ojogu | High | Open |
| Commit the `docker-compose.yml` pin | Ojogu | High | Open |
| Test an embed-blocked and an age-restricted video to confirm the `android_vr` fallback holds | Ojogu | Medium | Open |
| Alert on failed jobs by reason (counts of `Download failed` per day) so this is seen in hours, not days | Ojogu | Medium | Open |
| Log the resolution that was actually downloaded, so "succeeded at 360p" is visible | Ojogu | Medium | Open |
| Keep the plugin and server in step: pin both, or check their versions at startup and warn | Ojogu | Medium | Open |
| Update `learn.md` sections 5 and 12 for the new client order once tested (currently describes the old `web_safari` fallback) | Ojogu | Medium | Open |
| Correct the stale code comments about client capabilities | Ojogu | Low | Open |
| Decide whether to map more yt-dlp errors to user messages (e.g. YouTube private or unavailable) | Ojogu | Low | Open |

---

## Lessons Learned

- **"Format not available" can mean "no streams at all".** Look upstream of the format string (client, token, proxy) before changing it.
- **Test a theory before calling it the cause.** The version skew was real and worth fixing, but the symptom did not change. Reproduce read-only, change one thing, and re-measure.
- **Do not hide a tool's warnings.** The warning that would have explained this was switched off to keep logs tidy.
- **Fallbacks need a "good enough" check, not only an error check.** One that triggers only on blocks cannot improve quality, and one that depends on a single backup fails when the backup is gone.
- **Pin both halves of a client-server pair.** `:latest` on one side and `pip install -U` on the other will drift.
- **Check size and length before downloading anything in a test.** Metadata first, always, because bandwidth may be metered.
- **Private content is out of scope, and the message should say so.** Cookies only help when the exporting account has access.

---

*Postmortems are blameless. The goal is to understand what happened, not to assign fault. See [docs/README.md](../README.md) for the full documentation guide.*
