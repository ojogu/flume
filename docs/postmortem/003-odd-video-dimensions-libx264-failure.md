# Postmortem — A 480p transcode failed with "height 475 is not even"

## Incident Summary

| Field | Detail |
|---|---|
| **Date** | 2026-12-04 (the failure); code introduced 2026-08-16; fixed in code 2026-12-18 |
| **Duration** | About 4 months latent; one failure in the logs |
| **Severity** | Low |
| **Status** | Fix written and tested; not yet deployed |

**One-line summary:** A web job that downloaded an X video and then transcoded it to 480p failed because the resize step produced a frame 475 pixels high, and the H.264 encoder (libx264) only accepts even dimensions.

---

## Timeline

Times are UTC, from `backend/logs/app.log`, except where git is named.

| Time | Event |
|---|---|
| Aug 11 | `force_original_aspect_ratio=decrease` first appears in `processor.py`. |
| Aug 16 | Commit `d7646e0` adds the `resolution` and `orientation` params to video operations. `compress`, `resize` and `transcode` now scale into a target box with that filter. |
| Aug 18 | Commit `aae1a8c` ("ensure even dimensions for libx264") adds `ensure_even()`, which makes the *target box* even. It does not cover the size the video is fitted to inside the box. |
| Dec 4 23:10:54 | Web job `6bc95ad2` is created from an X link (2 steps: download, transcode to 480p) and dispatched. |
| Dec 4 23:11:05 | Download step completes (`input.mp4`). Transcode step starts. |
| Dec 4 23:11:07 | FFmpeg command: `-vf scale=480:480:force_original_aspect_ratio=decrease -c:v libx264 -c:a aac`. |
| Dec 4 23:11:08 | FFmpeg fails with exit 187. |
| Dec 4 23:11:11 | The step is marked failed with `h264 encoder failed because height 475 is not even`, then the job is marked failed. |
| Dec 9 | Found by accident while reading the logs for an unrelated TikTok failure. Cause identified by reading the code. |
| Dec 18 | Fix written (see Action Items) and verified against real `ffmpeg`. Not yet deployed. |

---

## Impact

- **One failed job** in the log: the transcode step of `6bc95ad2`. The user saw a failed job with a technical message. Whether they retried is not known.
- The failed job still counts toward the user's monthly limit, because only cancelled jobs and playlist children are excluded.
- No data loss. Nothing else in the log fails with this error. The 84 matching log lines are one failure repeated.
- The source video's dimensions were not logged, so it is not known how common this shape is. The 1:1 target box (`scale=480:480`) suggests a near-square source.

---

## Root Cause

1. `compress`, `resize` and `transcode` with a `resolution` look up a target box for the source's aspect ratio (here 480x480) and scale the video into it with `scale=W:H:force_original_aspect_ratio=decrease`.
2. `decrease` keeps the video's own aspect ratio, so the fitted size can be smaller than the box in one direction and can be odd. In production the source was fitted to 480x475.
3. libx264 with the default yuv420p pixel format cannot encode odd dimensions: it fails with `height not divisible by 2`. This was reproduced with real `ffmpeg` (a 960x950 clip fitted into 480x480 gives 480x475 and exit 187).
4. The Aug 18 fix made the *box* even but not the *fitted size*, so it addressed the lookup table and missed the real source of the odd number.

The user-facing text (`height 475 is not even`) is not ffmpeg's own wording. It comes from the error summarizer; ffmpeg itself says `height not divisible by 2 (480x475)`. This is inferred, as no such string exists in the code.

### A second, related cause found while fixing

Any libx264 encode of an odd-sized 4:2:0 source also fails, whatever the operation, for example `trim` of a VP9 clip that is 641x479. No such failure appears in the logs, but it is the same bug waiting for a source that triggers it. (An odd-sized 4:4:4 clip does not fail, which is why the first test clip did not reproduce it.)

### Contributing causes

- **A partial earlier fix.** The Aug 18 change treated the symptom in the preset table.
- **No tests.** The backend has no test directory, so no test ran a resize on a non-standard aspect ratio.
- **No source dimensions in the log**, so the real input shape had to be reconstructed.
- **Failed jobs use quota.**

---

## What Went Well

- The log kept the exact ffmpeg command, which pointed straight at the filter.
- The failure reproduced exactly with a generated clip and the real `ffmpeg`.
- The first attempt to reproduce the second cause did not fail (a 4:4:4 clip), and checking the baseline caught that before the fix was declared verified. It was redone with a VP9 4:2:0 clip.
- An unneeded change (rounding the meme caption band) was tested, found to be pointless because `pad` already rounds, and reverted.
- Verification covered every operation that could be affected, 15 cases in the first run and 7 for the odd-source case.

---

## What Went Wrong

- The bug was found by accident, 5 days after it happened. Nothing alerted on a failed transcode.
- An earlier fix for the same class of error (Aug 18) was incomplete: the error was fixed once and still reached production.
- The user-visible error mentions an encoder detail with no suggested action.
- The test script used for verification was thrown away, so nothing in the repo guards against this coming back.

---

## Action Items

| Action | Owner | Priority | Status |
|---|---|---|---|
| Fit videos into the target box with `force_divisible_by=2` in `compress`, `resize` and `transcode` (`_fit_scale`, `backend/src/service/processor.py`) | Unassigned | High | Done in code; not deployed |
| Use `-2` for the free side of an explicit-width or explicit-height resize | Unassigned | Medium | Done in code; not deployed |
| Crop odd-sized sources to even before every libx264 operation (`_ensure_even_input`) | Unassigned | Medium | Done in code; not deployed |
| Verify against real `ffmpeg`: the failing shape, 7 operations on an odd 4:2:0 source, and normal input unchanged | Unassigned | High | Done (15/15 and 7/7) |
| Deploy, then repeat a 480p transcode of a near-square video on production | Unassigned | High | Open |
| Add a regression test with generated clips (needs a test setup; the verification script was not kept) | Unassigned | Medium | Open |
| Log the source width and height when an ffmpeg step fails | Unassigned | Low | Open |
| Decide whether failed jobs should count toward the monthly limit | Unassigned | Low | Open |
| Alert on failed `transcode`, `resize` and `compress` steps | Unassigned | Low | Open |

### Found during the fix, not caused by it

| Finding | Priority | Status |
|---|---|---|
| Watermark positions `top_right`, `bottom_left`, `bottom_right` and `center` always fail: the code strips the letter `w` from `W-w`, leaving `640-`, which ffmpeg rejects. Only `top_left` works. | Medium | Open |
| Resolution presets fail for 4:3 sources: `derive_aspect_ratio` only knows 16:9, 9:16 and 1:1, so a 640x480 source raises an error. | Medium | Open |

---

## Lessons Learned

- When a fix addresses a symptom in a lookup table, check the code that uses the table too. The Aug 18 change made the box even but left the fitted size odd.
- Check that a reproduction actually fails before using it to prove a fix: the 4:4:4 test clip passed on unfixed code.
- A filter that keeps the aspect ratio can produce any size. Ask what the encoder needs, not only what the target says.
- Keep the test that proved the fix, or the next change can break it silently.
- Log the inputs a step failed on (here, the source dimensions), not just the error.

---

*Postmortems are blameless. The goal is to understand what happened, not to assign fault. See [docs-info.md](../docs-info.md) for the full documentation guide.*
