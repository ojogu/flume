# yt-dlp Layer

Fetches source media from other platforms and hands the pipeline a file with
structured metadata. It lives in `backend/src/service/downloader.py` and runs only
in Celery workers, never in the API process.

It does three things:

| Function | Purpose |
|----------|---------|
| `extract_info()` | Read metadata without downloading |
| `download()` | Fetch one media item into the job's workspace |
| `build_artifact()` | Turn the result into the `Artifact` the pipeline uses |

## Supported platforms

yt-dlp has well over a thousand extractors, but sites break often. Flume keeps its
own curated list in the `platforms` table, managed by admins and published at
`GET /v1/utils/platforms`. The orchestrator checks the detected platform against it
and fails the job if it is missing or switched off, so a broken site can be
disabled without a deploy.

## From URL to artifact

### 1. Metadata and content type

`extract_info()` keeps about 15 of the 100 or more fields yt-dlp returns.

| Content | Handling |
|---------|----------|
| Single video | One job |
| Playlist | One parent, one child job per selected entry |
| One post with several media at the same URL | One job, using the first entry |

Metadata is saved on the job before the download starts, so the API can show a
title and thumbnail straight away.

### 2. Format

The caller may ask for `best` (default), `smallest`, `480p`, `720p`, `1080p` or
`4k`. Audio sources accept only `best` and `smallest`. A resolution is a maximum:
`720p` means the best stream at or below 720 lines. Streams are merged into MP4
where possible.

### 3. Download

- Other sites get one attempt. YouTube tries several player clients, below.
- Files over 2 GB are rejected. Users' own uploads may be up to 3 GB.
- An optional proxy (`YT_PROXY_URL`) applies to every site.
- Cookies come from a file. TikTok has its own, separate from YouTube's.
- If the job is cancelled, a progress hook stops the download.

### 4. Artifact

The contract with the pipeline. Paths point to the local workspace.

```jsonc
{
  "id": "art_dQw4w9WgXcQ",
  "job_id": "…",
  "source": {
    "platform": "youtube",
    "video_id": "dQw4w9WgXcQ",
    "url": "https://youtube.com/watch?v=dQw4w9WgXcQ",
    "title": "…",
    "description": "…",
    "thumbnail": "https://…"
  },
  "file": { "path": "<workspace>/input.mp4", "size_bytes": 52428800, "container": "mp4" },
  "media": {
    "duration_seconds": 212.0, "width": 1920, "height": 1080, "fps": 30.0,
    "video_codec": "avc1…", "audio_codec": "mp4a…"
  },
  "status": "completed",
  "created_at": "2026-06-20T12:00:00Z"
}
```

yt-dlp's metadata can be incomplete, so operations that need exact dimensions or
duration run `ffprobe` on the file.

## YouTube

YouTube serves different streams depending on which of its apps is asking. yt-dlp
calls these *clients*. Flume tries them in order and moves on when one fails:

| Order | Client | Notes |
|-------|--------|-------|
| 1 | `web_embedded` | Streams up to 1080p. Only works if the owner allows embedding. |
| 2 | `android_vr` | Fallback. Listings show up to 2160p. |

Both need a **PO token**, which YouTube uses as evidence that the request comes from
a real app. The `pot-provider` container creates them. yt-dlp requests one itself
for `web_embedded`, but not for `android_vr` downloads, so Flume fetches that token
directly. Without it the download returns a 403.

`web_safari` was dropped because it stopped returning downloadable formats. The
incident is in
[postmortem 004](../postmortem/004-youtube-no-formats-and-tiktok-private-error.md).

## Errors

Raw yt-dlp errors are logged, and known ones become clear messages for the user.

- **Terminal**, such as a private post: stop, no other client can help.
- **Display only**, such as embedding disabled or age-restricted: still try the next
  client, and show this reason if they all fail.

If the last client fails, the formats it was offered are logged too. "Requested
format is not available" rarely says what actually went wrong.

## Planned, not built

- Playlist size limits by plan (originally 10, 40 and 100 videos).
- An explicit check that rejects live streams.
- A preference for H.264 and AAC streams. Today the best available is taken
  whatever its codec.
