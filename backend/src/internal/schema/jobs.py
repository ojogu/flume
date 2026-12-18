import uuid
from datetime import datetime

from pydantic import BaseModel

from src.model.job import JobOrigin, JobStatus, SourceType
from src.public.schema.jobs import JobResponse


class WebJobResponse(JobResponse):
    """POST /internal/jobs response. Same as the public JobResponse, but signed-in web
    jobs have no API key, so ``api_key_id`` may be null."""

    api_key_id: uuid.UUID | None = None


class RetryJobRequest(BaseModel):
    action: str = "retry"


class InternalJobResponse(BaseModel):
    """Job response for the internal/dashboard API — includes api_key_name."""

    model_config = {"from_attributes": True}

    id: uuid.UUID
    api_key_id: uuid.UUID | None = None
    api_key_name: str | None = None
    status: JobStatus
    source_uri: str | None
    source_type: SourceType
    origin: str = JobOrigin.API.value
    pipeline_steps: list | None = None
    outputs: list | None = None
    selection: dict | None = None
    source_metadata: dict | None = None
    error: str | None = None
    parent_job_id: uuid.UUID | None = None
    playlist_entry_index: int | None = None
    retry_count: int = 0
    max_retries: int = 3
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # playlist parents only (None for normal jobs): lets the UI render a folder
    child_count: int | None = None
    children_done: int | None = None
    children_failed: int | None = None


class InternalStepResponse(BaseModel):
    """A single pipeline step embedded in job detail responses."""

    model_config = {"from_attributes": True}

    id: uuid.UUID
    job_id: uuid.UUID
    step_index: int
    operation: str
    status: str
    input_artifact: dict | None = None
    output_artifact: dict | None = None
    output_url: str | None = None
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class InternalJobDetailResponse(InternalJobResponse):
    """Single job detail — includes embedded steps."""

    steps: list[InternalStepResponse] = []


class InternalJobListResponse(BaseModel):
    """Paginated list of jobs for the internal API."""

    total: int
    page: int
    per_page: int
    jobs: list[InternalJobResponse]
