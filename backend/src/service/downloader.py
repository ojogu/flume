# ── yt-dlp download layer  (dumb media adapter) ──────────────────────────────
# Three responsibilities:
#   extract_info   — pull metadata from a URL without downloading
#   download       — fetch media to an isolated job workspace
#   build_artifact — transform extracted info into the Artifact schema that the FFmpeg pipeline consumes

# This module is synchronous — it calls yt-dlp's Python API directly.
# Celery tasks invoke it from worker processes; it is never called from the FastAPI event loop.


import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.extractor.youtube import YoutubeIE

from src.schema.artifact import (
    Artifact,
    _ArtifactStatus,
    _FileInfo,
    _MediaInfo,
    _SourceInfo,
)
from src.schema.download import DownloadResult, _ExtractedInfo, _FormatPreference
from src.service.cancel import make_cancel_hook
from src.utils.config import config
from src.utils.ffprobe import probe_media
from src.utils.log import get_logger

logger = get_logger(__name__)

# format preference → yt-dlp format string lookup for video sources
_VIDEO_FORMAT_MAP: dict[_FormatPreference, str] = {
    _FormatPreference.BEST:      "bestvideo+bestaudio/best",
    _FormatPreference.SMALLEST:  "worstvideo+worstaudio/worst",
    _FormatPreference.RES_480P:  "bestvideo[height<=480]+bestaudio/best[height<=480]",
    _FormatPreference.RES_720P:  "bestvideo[height<=720]+bestaudio/best[height<=720]",
    _FormatPreference.RES_1080P: "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
    _FormatPreference.RES_4K:    "bestvideo[height<=2160]+bestaudio/best[height<=2160]",
}

# format preference → yt-dlp format string lookup for audio sources
_AUDIO_FORMAT_MAP: dict[_FormatPreference, str] = {
    _FormatPreference.BEST:     "bestaudio/best",
    _FormatPreference.SMALLEST: "worstaudio/worst",
}

# ── YouTube client configs ────────────────────
# A "client" is which YouTube app yt-dlp pretends to be. Tried in this order; the next one is used when the previous fails (see ``clients_for``).
# web_embedded: acts like a player embedded on another site. As of 2026-12-18 it is the only client that returns real streams up to 1080p (needs a PO token via bgutil). Only works for videos whose owner allows embedding.
# android_vr: needs a GVS PO token that yt-dlp does not request itself; we fetch one per attempt (``fetch_gvs_po_token``). With it, listings show up to 2160p; without it the download 403s. 
# Fallback.
# web_safari was dropped: YouTube serves it SABR-only, so it returns no
#   downloadable formats (yt-dlp issue #12482).

_POT_PROVIDER_BASE_URL = os.environ.get("POT_PROVIDER_BASE_URL", "")

_YOUTUBE_CLIENTS: tuple[str, ...] = ("web_embedded", "android_vr")

_ANDROID_VR_EXTRACTOR_ARGS: dict = {
    "youtube": {"player_client": ["android_vr"]},
}

# yt-dlp does not ask the PO-token server for android_vr's download ("GVS") token,
# so its media fetch gets a 403. We fetch one ourselves.
_GVS_TOKEN_TIMEOUT_S = 10


def fetch_gvs_po_token(video_id: str) -> str | None:
    """Ask the PO-token server for a download token bound to *video_id*.

    Returns ``None`` (and logs a warning) when the server is not configured or
    fails, so the caller can carry on without a token instead of failing the job.
    A token takes ~0.01 s to mint and is valid for hours; one per attempt is fine.
    """
    if not _POT_PROVIDER_BASE_URL:
        return None
    try:
        req = urllib.request.Request(
            f"{_POT_PROVIDER_BASE_URL.rstrip('/')}/get_pot",
            data=json.dumps({"content_binding": video_id}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=_GVS_TOKEN_TIMEOUT_S) as resp:
            token = json.load(resp).get("poToken")
        return token or None
    except Exception as exc:
        logger.warning(f"Could not fetch a PO token for {video_id}: {exc}")
        return None


def _youtube_video_id(url: str | None) -> str | None:
    """The video id in a YouTube URL, or ``None`` when there isn't one."""
    try:
        return YoutubeIE.extract_id(url) if url else None
    except Exception:
        return None


_WEB_EMBEDDED_EXTRACTOR_ARGS: dict = {
    "youtube": {
        "player_client": ["web_embedded"],
        "fetch_pot": ["always"],
    },
}
if _POT_PROVIDER_BASE_URL:
    _WEB_EMBEDDED_EXTRACTOR_ARGS["youtubepot-bgutilhttp"] = {
        "base_url": [_POT_PROVIDER_BASE_URL],
    }

_YOUTUBE_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")


# ── Private helpers───────────────


def _resolve_format_string(fmt: _FormatPreference, source_type: str) -> str:
    """Translate a FormatPreference + source_type into a yt-dlp format string."""
    if source_type == "audio":
        return _AUDIO_FORMAT_MAP[fmt]
    return _VIDEO_FORMAT_MAP[fmt]


class _YdlLogger:
    """Routes yt-dlp's messages into our structlog logger.

    yt-dlp sends progress and chatter through ``debug`` (dropped here) and its
    warnings through ``warning``. Keeping warnings visible matters: a missing PO
    token or a version mismatch shows up *only* as a warning, and the final
    "Requested format is not available" error says nothing about the real cause.
    yt-dlp errors are also raised as ``DownloadError`` and logged by the caller,
    so they are logged here at warning level to avoid double error entries.
    """

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        logger.warning(f"yt-dlp: {msg}")

    def error(self, msg: str) -> None:
        logger.warning(f"yt-dlp error: {msg}")


# (substring of yt-dlp's message, lowercase) -> message safe to show the user.
#
# TERMINAL: expected failures that no other client can fix, so we stop trying
# (e.g. a private post).
_TERMINAL_ERRORS: list[tuple[str, str]] = [
    (
        "do not have permission to view this post",
        "This post is private or restricted, so it can't be downloaded. "
        "Only public posts are supported.",
    ),
]

# DISPLAY-ONLY: change what the user sees but do NOT stop the fallback, because
# another client may still succeed (e.g. android_vr for an embed-blocked video).
_DISPLAY_ERRORS: list[tuple[str, str]] = [
    (
        "playback on other websites has been disabled",
        "This video can't be downloaded: its owner has restricted playback "
        "outside YouTube.",
    ),
    (
        "confirm your age",
        "This video is age-restricted, so it can't be downloaded.",
    ),
]


def _error_chain(exc: BaseException):
    """*exc* and the earlier failures it was raised ``from`` (cycle-safe)."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__


def is_terminal_error(exc: BaseException) -> bool:
    """True when retrying with another client cannot help (this attempt only)."""
    msg = str(exc).lower()
    return any(needle in msg for needle, _ in _TERMINAL_ERRORS)


def classify_download_error(exc: BaseException) -> str | None:
    """Return a user-facing message for a known failure, else ``None``.

    Looks at *exc* and the earlier attempts chained to it, so a final
    ``403`` from the backup client still reports the first client's real cause
    (e.g. the owner disabled embedding). Callers fall back to their generic
    message ("Download failed" / "Processing failed") when this returns ``None``.
    The raw error is still logged by the caller; only the stored message changes.
    """
    for e in _error_chain(exc):
        msg = str(e).lower()
        for needle, message in (*_TERMINAL_ERRORS, *_DISPLAY_ERRORS):
            if needle in msg:
                return message
    return None


# Failures caused by the link itself, on top of the ones we have a message for.
_USER_CAUSES = (
    "unsupported url",
    "is not a valid url",
    "private video",
    "video unavailable",
    "exceeds size limit",
)


def is_user_side_failure(exc: BaseException) -> bool:
    """True when the link is the problem (private, removed, too large), not Flume.

    Callers log these as warnings. Anything unknown stays an error.
    """
    if classify_download_error(exc):
        return True
    return any(
        needle in str(e).lower() for e in _error_chain(exc) for needle in _USER_CAUSES
    )


def log_format_diagnostics(url: str, client: str, exc: BaseException) -> None:
    """Best-effort: log what formats *client* actually offered for *url*.

    "Requested format is not available" usually means the client returned no
    real streams (e.g. only storyboard images because no PO token arrived), which
    the error text does not reveal. This lists what came back. It never raises:
    a diagnostics failure must not mask the original download error.
    Skipped for terminal failures (see ``is_terminal_error``).
    """
    if is_terminal_error(exc):
        return
    try:
        opts = _build_ydl_opts("/tmp", "best", download=False, client=client, url=url)
        opts["ignore_no_formats_error"] = True
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False) or {}
        formats = info.get("formats") or []
        summary = [
            f"{f.get('format_id')}:{f.get('ext')}:{f.get('height') or '-'}p:"
            f"{(f.get('vcodec') or 'none')[:4]}/{(f.get('acodec') or 'none')[:4]}"
            for f in formats[:15]
        ]
        logger.warning(
            f"Format diagnostics for {url} (client={client}): "
            f"{len(formats)} formats offered {summary}"
        )
    except Exception as diag_exc:
        logger.warning(f"Format diagnostics failed for {url} (client={client}): {diag_exc}")


def _host(url: str | None) -> str:
    return (urlparse(url or "").hostname or "").lower()


def _is_youtube(url: str | None) -> bool:
    host = _host(url)
    return any(host == h or host.endswith("." + h) for h in _YOUTUBE_HOSTS)


def clients_for(url: str) -> tuple[str, ...]:
    """Player clients to try, in order. Only YouTube has more than one."""
    return _YOUTUBE_CLIENTS if _is_youtube(url) else _YOUTUBE_CLIENTS[-1:]


def should_try_next_client(exc: BaseException, client_index: int, total: int) -> bool:
    """True when a failed attempt should fall through to the next client.

    Any failure moves on, except expected ones (e.g. a private post) where another
    client cannot help, and the last client, which has nothing left to try.
    """
    return client_index < total - 1 and not is_terminal_error(exc)


def _cookie_file_for(url: str | None) -> str | None:
    """Cookie file for *url*'s site. TikTok has its own session file."""
    host = _host(url)
    if host == "tiktok.com" or host.endswith(".tiktok.com"):
        if os.path.exists(config.ytdlp_tiktok_cookie_file):
            return config.ytdlp_tiktok_cookie_file
        logger.warning(f"TikTok cookie file {config.ytdlp_tiktok_cookie_file} not found, using default cookies")
    return config.ytdlp_cookie_file


def _build_ydl_opts(
    workspace_dir: str,
    format_string: str,
    download: bool = True,
    client: str = "android_vr",
    url: str | None = None,
) -> dict:
    """Construct the options dict passed to yt-dlp's YoutubeDL.

    *client* selects the YouTube player client (see the client configs above);
    it has no effect on other sites. *url* picks the per-site cookie file.
    """
    extractor_args = (
        _WEB_EMBEDDED_EXTRACTOR_ARGS if client == "web_embedded"
        else _ANDROID_VR_EXTRACTOR_ARGS
    )
    if client == "android_vr" and _is_youtube(url):
        video_id = _youtube_video_id(url)
        token = fetch_gvs_po_token(video_id) if video_id else None
        if token:
            # copy: the module-level dict is shared and must stay token-free
            extractor_args = {
                "youtube": {
                    **_ANDROID_VR_EXTRACTOR_ARGS["youtube"],
                    "po_token": [f"android_vr.gvs+{token}"],
                }
            }

    opts: dict = {
        "outtmpl": str(Path(workspace_dir) / "input.%(ext)s"),
        "format": format_string,
        "quiet": True,
        "logger": _YdlLogger(),
        "merge_output_format": "mp4",
        "js_runtimes": {"deno": {}},
        "remote_components": ["ejs:github"],
        "extractor_args": extractor_args,
    }

    if not download:
        opts["skip_download"] = True

    cookie_file = _cookie_file_for(url)
    if cookie_file:
        opts["cookiefile"] = cookie_file

    if config.yt_proxy_url:
        opts["proxy"] = config.yt_proxy_url

    return opts


def _get_file_size(path: str) -> int:
    """Return file size in bytes, following symlinks if needed."""
    return os.stat(path, follow_symlinks=True).st_size


def assert_size_under_limit(path: str, limit: int | None = None) -> None:
    """Raise ValueError if file exceeds ``limit`` (default: the max download size)."""
    limit = limit or config.max_download_size_bytes
    size = _get_file_size(path)
    if size > limit:
        limit_mb = limit / (1024 * 1024)
        actual_mb = size / (1024 * 1024)
        logger.warning(f"File size {actual_mb:.1f} MB exceeds limit {limit_mb:.1f} MB")
        raise ValueError("Downloaded file exceeds size limit")


def guess_container(path: str) -> str:
    """Extract the file extension (without dot) as the container name."""
    return Path(path).suffix.lstrip(".") or "unknown"


def _safe_float(value: object) -> float | None:
    """Coerce *value* to float, returning None on failure."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pick_thumbnail(raw: dict) -> str | None:
    """Best preview image URL from a yt-dlp info dict.

    yt-dlp sets ``thumbnail`` to its preferred choice; otherwise ``thumbnails`` is
    sorted worst-to-best, so the last entry is the best.
    """
    if raw.get("thumbnail"):
        return raw["thumbnail"]
    for t in reversed(raw.get("thumbnails") or []):
        if t and t.get("url"):
            return t["url"]
    return None


def _raw_to_extracted_info(raw: dict) -> _ExtractedInfo:
    """Pull just the fields we need from yt-dlp's response.

    yt-dlp returns ~100+ fields; we only keep the ~15 that the pipeline actually uses.
    """
    is_playlist = raw.get("_type") == "playlist"

    if is_playlist:
        raw_entries: list[dict] = raw.get("entries") or []
        entries = [_raw_to_extracted_info(e) for e in raw_entries if e is not None]

        return _ExtractedInfo(
            platform=(raw.get("extractor_key") or "unknown").lower(),
            video_id=raw.get("id") or "playlist",
            url=raw.get("webpage_url") or "",
            title=raw.get("title") or "",
            description=raw.get("description"),
            # playlists often have no image of their own — fall back to the first entry's
            thumbnail=_pick_thumbnail(raw) or next((e.thumbnail for e in entries if e.thumbnail), None),
            is_playlist=True,
            playlist_title=raw.get("title"),
            playlist_count=raw.get("playlist_count") or len(entries),
            entries=entries or None,
        )

    return _ExtractedInfo(
        platform=(raw.get("extractor_key") or "unknown").lower(),
        video_id=raw.get("id") or "unknown",
        url=raw.get("webpage_url") or "",
        title=raw.get("title") or "",
        description=raw.get("description"),
        thumbnail=_pick_thumbnail(raw),
        duration_seconds=_safe_float(raw.get("duration")),
        width=raw.get("width"),
        height=raw.get("height"),
        fps=raw.get("fps"),
        video_codec=raw.get("vcodec"),
        audio_codec=raw.get("acodec"),
        video_bitrate=round(raw["vbr"]) if raw.get("vbr") else None,
        audio_bitrate=round(raw["abr"]) if raw.get("abr") else None,
        ext=raw.get("ext"),
    )


def build_source_meta(info: _ExtractedInfo) -> dict:
    """Pre-populate Job.source_metadata before download starts.

    Allows the API to return media metadata without waiting for download to complete.
    """
    return {
        "source": {
            "platform": info.platform,
            "video_id": info.video_id,
            "url": info.url,
            "title": info.title,
            "description": info.description,
            "thumbnail": info.thumbnail,
        },
        "media": {
            "duration_seconds": info.duration_seconds,
            "width": info.width,
            "height": info.height,
            "fps": info.fps,
            "video_codec": info.video_codec,
            "audio_codec": info.audio_codec,
            "video_bitrate": info.video_bitrate,
            "audio_bitrate": info.audio_bitrate,
        },
    }


def build_playlist_source_meta(info: _ExtractedInfo, selected_count: int) -> dict:
    """source_metadata for a playlist parent job (the "folder").

    Carries the same ``source`` keys as a normal job (so title/thumbnail lookups
    work unchanged) plus a ``playlist`` block with entry counts.
    """
    return {
        "source": {
            "platform": info.platform,
            "video_id": info.video_id,
            "url": info.url,
            "title": info.playlist_title or info.title,
            "description": info.description,
            "thumbnail": info.thumbnail,
        },
        "playlist": {
            "count": info.playlist_count,
            "selected_count": selected_count,
        },
    }


# ── Public API ───────────────────────────────────────────────────────────────


def extract_info(url: str) -> _ExtractedInfo:
    """Pull metadata from *url* without downloading any media.

    Returns a clean ``ExtractedInfo`` — no raw yt-dlp dicts, no subtitles, no format lists, no HTTP metadata.  Use ``.is_playlist`` and ``.entries`` for playlist detection.

    Raises ``yt_dlp.utils.DownloadError`` (or subclasses) on failure.
    """
    opts = _build_ydl_opts(
        workspace_dir="/tmp",
        format_string="best",
        download=False,
        url=url,
    )
    with yt_dlp.YoutubeDL(opts) as ydl:
        logger.info(f"Extracting metadata from {url}")
        raw = ydl.extract_info(url, download=False)
        logger.info(f"Metadata extracted — type={raw.get('_type', 'video')}, title={raw.get('title', 'unknown')}")
        return _raw_to_extracted_info(raw)
    #TODO: error handling


def download(
    url: str,
    workspace_dir: str,
    *,
    fmt: _FormatPreference = _FormatPreference.BEST,
    source_type: str = "video",
    playlist_item: int = 1,
    job_id: str | None = None,
) -> DownloadResult:
    """Download media from *url* into *workspace_dir*.

    Args:
        url: The media URL to download.
        workspace_dir: Absolute path to the job's isolated workspace directory. Must already exist (caller creates it).
        fmt: Quality preference — default BEST.
        source_type: ``"video"`` or ``"audio"`` — affects format-string selection.
        playlist_item: 1-based entry to fetch when *url* resolves to a multi-entry
            post (e.g. an X quote post whose entries all share one URL). A job
            downloads exactly one media item; for plain single-video URLs this is a no-op.
        job_id: when given, the download aborts (raising ``JobCancelled``) as soon as
            that job is cancelled, so a cancelled job stops using bandwidth.

    Returns:
        A ``DownloadResult`` with the local file path, stripped-down metadata, and pre-built ``Artifact`` schema ready for the FFmpeg pipeline.

    Raises:
        yt_dlp.utils.DownloadError:  Download or extraction failure.
        ValueError: File exceeds ``max_download_size_bytes``.
    """
    format_string = _resolve_format_string(fmt, source_type)

    # YouTube: try each client in order (see _YOUTUBE_CLIENTS); other sites: one attempt.
    raw: dict = {}
    failed: list[BaseException] = []
    clients = clients_for(url)
    for i, client in enumerate(clients):
        opts = _build_ydl_opts(workspace_dir, format_string, download=True, client=client, url=url)
        opts["playlist_items"] = str(playlist_item)
        if job_id:
            opts["progress_hooks"] = [make_cancel_hook(job_id)]
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                logger.info(f"Downloading {url} (format={fmt.value}, client={client}, item={playlist_item})")
                raw = ydl.extract_info(url, download=True)
                logger.info(f"Download complete — title={raw.get('title', 'unknown')} (client={client})")
                break
        except yt_dlp.utils.DownloadError as exc:
            if should_try_next_client(exc, i, len(clients)):
                logger.warning(f"{client} failed for {url}, trying {clients[i + 1]}: {exc}")
                failed.append(exc)
                continue
            log_format_diagnostics(url, client, exc)
            if failed:
                # keep the earlier clients' causes reachable for classify_download_error
                raise exc from failed[-1]
            raise

    # A multi-entry URL comes back as a playlist wrapper around the one entry we
    # asked for — unwrap it so the artifact carries that video's real metadata.
    if raw.get("_type") == "playlist":
        entries = [e for e in (raw.get("entries") or []) if e is not None]
        if entries:
            raw = entries[0]

    ext = raw.get("ext", "mp4")
    local_path = str(Path(workspace_dir) / f"input.{ext}")

    if not os.path.exists(local_path):
        files = sorted(Path(workspace_dir).iterdir())
        if files:
            local_path = str(files[0])
        else:
            logger.error(f"No file found in workspace: {workspace_dir}")
            raise FileNotFoundError("Downloaded file not found")

    assert_size_under_limit(local_path)

    extracted = _raw_to_extracted_info(raw)
    artifact = build_artifact(extracted, local_path, job_id="unknown")

    return DownloadResult(
        local_path=local_path,
        metadata=extracted,
        artifact=artifact,
    )


def build_artifact(info: _ExtractedInfo, local_path: str, job_id: str = "unknown") -> Artifact:
    """Transform extracted info into a canonical ``Artifact`` schema.

    This is a pure data transformation — no I/O, no side effects.
    The returned ``Artifact`` is the contract between the yt-dlp layer and the FFmpeg layer; FFmpeg workers read from it and never call ffprobe.

    *job_id* is bound after the artifact is created (the Celery task knows the job ID; the downloader itself doesn't).
    """
    source = _SourceInfo(
        platform=info.platform,
        video_id=info.video_id,
        url=info.url,
        title=info.title,
        description=info.description,
        thumbnail=info.thumbnail,
    )

    try:
        size_bytes = _get_file_size(local_path)
    except OSError:
        size_bytes = 0

    container = guess_container(local_path)

    file_info = _FileInfo(
        path=local_path,
        size_bytes=size_bytes,
        container=container,
    )

    media = _MediaInfo(
        duration_seconds=info.duration_seconds or 0.0,
        width=info.width,
        height=info.height,
        fps=info.fps,
        video_codec=info.video_codec,
        audio_codec=info.audio_codec,
        video_bitrate=info.video_bitrate,
        audio_bitrate=info.audio_bitrate,
    )

    return Artifact(
        id=f"art_{info.video_id}",
        job_id=job_id,
        source=source,
        file=file_info,
        media=media,
        status=_ArtifactStatus.COMPLETED,
        created_at=datetime.now(timezone.utc),
    )


def build_artifact_from_local(
    local_path: str,
    source_uri: str,
    job_id: str = "unknown",
) -> Artifact:
    """Build an artifact from a local file without yt-dlp metadata.

    Used for upload-sourced jobs (R2 → workspace). MediaInfo fields are populated by probing the file with ffprobe so the Artifact accurately reflects the media on disk.
    """
    try:
        size_bytes = _get_file_size(local_path)
    except OSError:
        size_bytes = 0

    container = guess_container(local_path)

    source = _SourceInfo(
        platform="upload",
        video_id=Path(source_uri).stem,
        url=source_uri,
        title=Path(source_uri).stem or "video",
    )
    file_info = _FileInfo(
        path=local_path,
        size_bytes=size_bytes,
        container=container,
    )
    media = probe_media(local_path)

    return Artifact(
        id=f"art_{Path(source_uri).stem}",
        job_id=job_id,
        source=source,
        file=file_info,
        media=media,
        status=_ArtifactStatus.COMPLETED,
        created_at=datetime.now(timezone.utc),
    )
