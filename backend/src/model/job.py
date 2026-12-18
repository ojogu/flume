import enum
import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, relationship

from .base import BaseModel


class JobStatus(str, enum.Enum):
    # non-terminal
    PENDING = "pending" #Job created, queued, not picked up by a worker yet
    PROCESSING = "processing" #	Worker is actively downloading/processing

    # terminal
    SUCCEEDED = "succeeded" #Everything completed successfully — all pipeline steps/download passed
    PARTIAL_SUCCESS = "partial_success" #Some entries in a playlist failed but at least one succeeded
    FAILED = "failed" #Job could not complete (download error, FFmpeg failure, size limit exceeded, etc.)
    DEAD = "dead" #Job exceeded max retries — no further processing will occur
    CANCELLED = "cancelled" #User cancelled the job before it finished — workers stop at the next check and discard output


TERMINAL_JOB_STATUSES = {JobStatus.SUCCEEDED, JobStatus.PARTIAL_SUCCESS, JobStatus.FAILED, JobStatus.DEAD, JobStatus.CANCELLED} #once a job reaches any of these, no further processing occurs.


class JobOrigin(str, enum.Enum):
    """Origin of a job — distinguishes web-initiated from API-initiated jobs for history filtering."""
    WEB = "web"
    API = "api"
    BOT = "bot"


class SourceType(str, enum.Enum):
    VIDEO = "video"
    AUDIO = "audio"


class StepStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Job(BaseModel):
    """Persisted job record — created on POST /job, tracks lifecycle from pending through complete/failed."""
    # Null for signed-in web jobs, which are owned by user_id alone.
    api_key_id: Mapped[uuid.UUID | None] = sa.Column(
        sa.UUID,
        sa.ForeignKey("api_keys.id", ondelete="CASCADE"),
        nullable=True,
    )
    # Direct owner. Empty on rows created before the backfill runs.
    user_id: Mapped[uuid.UUID | None] = sa.Column(
        sa.UUID,
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = sa.Column(
        sa.String,
        nullable=False,
        default=JobStatus.PENDING.value,
    )
    source_uri: Mapped[str | None] = sa.Column(sa.Text, nullable=True)
    source_type: Mapped[str] = sa.Column(sa.String, nullable=False)
    pipeline_steps: Mapped[dict | None] = sa.Column(JSONB, nullable=True)
    outputs: Mapped[dict | None] = sa.Column(JSONB, nullable=True)
    # user's playlist entry selection (1-based ints); null = process all entries
    selection: Mapped[dict | None] = sa.Column(JSONB, nullable=True)
    # SourceInfo + MediaInfo stored after download: FFmpeg pipeline reads this instead of running ffprobe on the downloaded file. 
    # Null until the worker completes the download/extraction phase.
    source_metadata: Mapped[dict | None] = sa.Column(JSONB, nullable=True)
    error: Mapped[str | None] = sa.Column(sa.Text, nullable=True)
    completed_at: Mapped[datetime | None] = sa.Column(sa.DateTime(timezone=True), nullable=True)

    # 1-based position within a playlist (null for non-playlist jobs)
    playlist_entry_index: Mapped[int | None] = sa.Column(sa.Integer, nullable=True)

    # optional self-referential FK for playlist fan-out children
    parent_job_id: Mapped[uuid.UUID | None] = sa.Column(
        sa.UUID,
        sa.ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # retry tracking — incremented on each user-initiated retry
    retry_count: Mapped[int] = sa.Column(sa.Integer, nullable=False, default=0)
    max_retries: Mapped[int] = sa.Column(sa.Integer, nullable=False, default=3)

    # origin tracking — distinguishes web-initiated from API-initiated jobs
    origin: Mapped[str] = sa.Column(
        sa.String(16),
        nullable=False,
        default=JobOrigin.API.value,
        index=True,
    )

    api_key: Mapped["ApiKey | None"] = relationship("ApiKey", back_populates="jobs")
    job_steps: Mapped[list["JobStep"]] = relationship("JobStep", back_populates="job")
    # child jobs (playlist fan-out); parent side of the self-referential relationship
    children: Mapped[list["Job"]] = relationship("Job", backref="parent", remote_side="Job.id")


class JobStep(BaseModel):
    """Per-step execution record — tracks input/output artifacts and error detail for each pipeline step."""
    job_id: Mapped[uuid.UUID] = sa.Column(
        sa.UUID,
        sa.ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_index: Mapped[int] = sa.Column(sa.Integer, nullable=False)
    operation: Mapped[str] = sa.Column(sa.Text, nullable=False)
    status: Mapped[str] = sa.Column(
        sa.String,
        nullable=False,
        default=StepStatus.PENDING.value,
    )
    input_artifact: Mapped[dict | None] = sa.Column(JSONB, nullable=True)
    output_artifact: Mapped[dict | None] = sa.Column(JSONB, nullable=True)
    error: Mapped[str | None] = sa.Column(sa.Text, nullable=True)
    started_at: Mapped[datetime | None] = sa.Column(sa.DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = sa.Column(sa.DateTime(timezone=True), nullable=True)

    job: Mapped["Job"] = relationship("Job", back_populates="job_steps")
