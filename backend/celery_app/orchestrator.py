# ── Orchestrator task (orchestrator queue) ─────────────────────────────────
# Responsibilities:
#   1. Extract metadata from the source URL
#   2. Validate platform against supported platforms catalog
#   3. Detect playlist → fan out child jobs / single → dispatch download
#   4. Create JobStep records for the implicit download step + user pipeline
#   5. Route the actual download to the download_queue
#
# Runs on the **orchestrator** queue (few workers, lightweight tasks).
# ──────────────────────────────────────────────────────────────────────────

import time

from celery_app.celery import bg_task
from celery_app.utils import run_async_in_sync
from src.model.event import EventType
from src.model.job import Job, JobStatus
from src.service.downloader import (
    build_playlist_source_meta,
    build_source_meta,
    classify_download_error,
    extract_info,
    is_user_side_failure,
)
from src.service.jobs import JobService
from src.utils.log import get_logger

logger = get_logger(__name__)


@bg_task.task(
    name="jobs.orchestrator.process",
    queue="orchestrator_queue",
    max_retries=3,
    default_retry_delay=60,
    acks_late=True,
)
def process_job(job_id: str):
    """Orchestrate a single job: detect playlist, fan out, or dispatch download.

    Runs synchronously but bridges to async for DB and storage calls.
    The ``task_id`` is set to the job UUID by the caller (``route/job.py``)
    so Celery monitoring tools (Flower, CLI) display the application job ID.
    """
    run_async_in_sync(_process_job_async(job_id))


async def _process_job_async(job_id: str):
    from src.service.events import EventService
    from src.service.jobs import JobService
    from src.service.platform import PlatformService
    from src.utils.db import get_async_db_session

    async with get_async_db_session() as db:
        job_service = JobService(db)
        event_service = EventService(db)
        platform_service = PlatformService(db)
        job = await job_service.get_job(job_id)

        if not job:
            logger.error(f"Job {job_id} not found — aborting")
            return

        if job.status != JobStatus.PENDING.value:
            logger.warning(
                f"Job {job_id} is not PENDING (status={job.status}) — aborting"
            )
            return

        # mark as processing
        await job_service.update_status(job.id, JobStatus.PROCESSING)

        await event_service.emit(
            event_type=EventType.JOB_PROCESSING,
            resource_id=job.id,
            data={
                "job_id": str(job.id),
                "status": JobStatus.PROCESSING.value,
                "source_uri": job.source_uri,
                "source_type": job.source_type,
            },
            api_key_id=job.api_key_id,
        )

        try:
            # join operations have no source_uri — skip yt-dlp extraction and go straight to processing
            if not job.source_uri or job.source_uri.startswith("uploads/"):
                await _handle_single(job_service, job)
            else:
                # extract metadata, check if playlist — this is synchronous yt-dlp, runs in thread
                info = extract_info(job.source_uri)

                # validate platform before proceeding
                platform = await platform_service.get_platform_by_slug(info.platform)
                if not platform:
                    error_msg = (
                        f"Unsupported platform: '{info.platform}'. "
                        f"This platform has not been added to Flume yet."
                    )
                    logger.warning(f"Job {job_id} — {error_msg}")
                    await job_service.set_source_metadata(
                        job.id,
                        {
                            "source": {
                                "platform": info.platform,
                                "url": job.source_uri,
                            },
                            "failure": {"reason": "unsupported_platform"},
                        },
                    )
                    await job_service.update_status(
                        job.id, JobStatus.FAILED, error=error_msg
                    )
                    await event_service.emit(
                        event_type=EventType.JOB_FAILED,
                        resource_id=job.id,
                        data={
                            "job_id": str(job.id),
                            "status": JobStatus.FAILED.value,
                            "error": error_msg,
                        },
                        api_key_id=job.api_key_id,
                    )
                    return

                if not platform.is_active:
                    error_msg = f"Platform '{info.platform}' is currently disabled."
                    if platform.limitations:
                        error_msg += f" Reason: {platform.limitations}"
                    logger.warning(f"Job {job_id} — {error_msg}")
                    await job_service.set_source_metadata(
                        job.id,
                        {
                            "source": {
                                "platform": info.platform,
                                "url": job.source_uri,
                            },
                            "failure": {
                                "reason": "platform_disabled",
                                "reason_detail": platform.limitations,
                            },
                        },
                    )
                    await job_service.update_status(
                        job.id, JobStatus.FAILED, error=error_msg
                    )
                    await event_service.emit(
                        event_type=EventType.JOB_FAILED,
                        resource_id=job.id,
                        data={
                            "job_id": str(job.id),
                            "status": JobStatus.FAILED.value,
                            "error": error_msg,
                        },
                        api_key_id=job.api_key_id,
                    )
                    return

                # cancelled while the metadata was being resolved: don't fan out or download
                if await job_service.should_stop(job.id):
                    logger.info(f"Job {job_id} cancelled during extraction — not dispatching")
                    return

                if info.is_playlist and not _is_single_post(info):
                    await _handle_playlist(job_service, job, info)
                elif info.is_playlist:
                    # One post with several media (e.g. an X quote post): its entries
                    # all share one URL, so children couldn't tell them apart. Process
                    # the post as a single job for its own media (entry 1).
                    logger.info(
                        f"Job {job_id} — multi-media post, using entry 1 of {info.playlist_count}"
                    )
                    meta = build_source_meta(info.entries[0])
                    await job_service.set_source_metadata(job.id, meta)
                    await _handle_single(job_service, job)
                else:
                    meta = build_source_meta(info)
                    await job_service.set_source_metadata(job.id, meta)
                    await _handle_single(job_service, job)
        except Exception as e:
            if await job_service.get_status(job.id) == JobStatus.CANCELLED.value:
                logger.info(f"Job {job_id} orchestration stopped ({e}) — job was cancelled")
                return
            if is_user_side_failure(e):
                logger.warning(f"Orchestration failed for job {job_id}: {e}")
            else:
                logger.exception(f"Orchestration failed for job {job_id}: {e}")
            user_error = classify_download_error(e) or "Processing failed"
            await job_service.update_status(
                job.id, JobStatus.FAILED, error=user_error
            )
            await event_service.emit(
                event_type=EventType.JOB_FAILED,
                resource_id=job.id,
                data={
                    "job_id": str(job.id),
                    "status": JobStatus.FAILED.value,
                    "error": user_error,
                },
                api_key_id=job.api_key_id,
            )


def _is_single_post(info) -> bool:
    """True when a multi-entry result is one post carrying several media.

    Real playlists (YouTube etc.) give each entry its own URL, so children can
    download their own video. Posts like X quote posts give every entry the
    same URL, so fanning out would just fetch the same media repeatedly.
    """
    entries = info.entries or []
    return len(entries) > 1 and len({e.url for e in entries}) == 1


async def _handle_single(job_service: JobService, job: Job):
    """Create JobSteps for a single video and dispatch the download task."""
    from celery_app.download import download_task

    start = time.perf_counter()
    logger.info(f"Job processing started: {job.id}")

    # full pipeline is already on the job (download injected as step 0 at route level)
    for i, step in enumerate(job.pipeline_steps):
        await job_service.create_job_step(job.id, i, step.get("operation", "unknown"))

    logger.info(
        f"Job {job.id} — created {len(job.pipeline_steps)} steps, dispatching download",
    )

    # dispatch download — Celery task_id == job UUID for monitoring
    download_task.apply_async(args=[str(job.id)], task_id=str(job.id))

    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(f"Job dispatch complete: {job.id} — duration_ms={duration_ms:.2f}")


async def _handle_playlist(job_service: JobService, parent: Job, info):
    """Fan out into child jobs — one per selected playlist entry."""
    from celery_app.download import download_task

    start = time.perf_counter()
    logger.info(f"Playlist fanout started: parent={parent.id}, entries={info.playlist_count}")

    # validate selection against playlist
    selection = _resolve_selection(parent, info)
    if selection is None:
        await job_service.update_status(parent.id, JobStatus.FAILED)
        return

    # resolve per-entry URLs + metadata from extracted info
    entry_metas = [(info.entries[i].url, info.entries[i]) for i in selection]

    # the parent is shown as a folder in history — give it a title/thumbnail/count
    await job_service.set_source_metadata(
        parent.id, build_playlist_source_meta(info, len(entry_metas))
    )

    children = await job_service.create_child_jobs(
        parent_job=parent,
        entry_metas=entry_metas,
        pipeline_steps=parent.pipeline_steps,
        outputs=parent.outputs,
    )

    if not children:
        await job_service.update_status(
            parent.id, JobStatus.FAILED, error="No valid playlist entries"
        )
        return

    # create JobSteps + dispatch each child
    for child in children:
        for i, step in enumerate(child.pipeline_steps):
            await job_service.create_job_step(
                child.id, i, step.get("operation", "unknown")
            )

        download_task.apply_async(args=[str(child.id)], task_id=str(child.id))

    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(f"Parent {parent.id!s} — fanned out {len(children)} child jobs — duration_ms={duration_ms:.2f}")


def _resolve_selection(parent: Job, info) -> list[int] | None:
    """Return 0-based entry indices to process.

    If the parent has a stored ``selection`` (1-based ints from the request),
    convert them to 0-based and filter out-of-bounds.  Otherwise select every
    entry.  Returns ``None`` when the playlist is empty.
    """
    total = info.playlist_count or 0
    if total == 0:
        logger.warning(f"Playlist {parent.id!s} has no entries")
        return None

    if parent.selection:
        entries = parent.selection.get("entries", [])
        return [i - 1 for i in entries if 1 <= i <= total]

    return list(range(total))
