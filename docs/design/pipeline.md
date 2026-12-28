# Job Pipeline

How a job request becomes a finished file: the model behind operations, the
checks at submission, and what the workers do. For how source media is fetched,
see [yt-dlp-layer.md](./yt-dlp-layer.md).

## Core terms

| Term | Meaning |
|------|---------|
| **Job** | One user request, tracked from submission to completion. The user sees this. |
| **Pipeline spec** | The ordered operations the job should run. Stored on the job as `pipeline_steps`. |
| **Job step** | The execution record of one operation: status, timing, error, output artifact. |
| **Artifact** | Metadata describing a file a step produced: source, file, media properties. |
| **Submission time** | The API is still handling the request. Errors here are cheap, no compute is spent. |
| **Runtime** | A worker is processing the job. Errors here are expensive. |

One job, one pipeline, many steps. `jobs` is the recipe and `job_steps` is the
cooking log: the recipe says "trim, then compress", the log says when each
started, finished, and what it produced.

## The three-layer model

Every operation is described in two independent ways, with the operation itself
in the middle.

| Layer | Audience | Question it answers |
|-------|----------|---------------------|
| **Capability** | Developers | What can Flume do? |
| **Operation** | Developers and end users | What should run? |
| **Execution** | The engine | How does the engine treat it? |

| Operation | Capability | Execution category | Accepts | Produces |
|-----------|------------|--------------------|---------|----------|
| `trim`, `cut`, `compress` | transform | transformative | video, audio | same as input |
| `transcode`, `resize`, `watermark`, `subtitle`, `mute` | transform | transformative | video | video |
| `meme` | transform | transformative | video, audio, image | same as input |
| `join` | combine | combinatory | video, audio | same as input |
| `extract_audio` | extract | conversion | video | audio |
| `thumbnail` | extract | conversion | video | image |
| `gif` | generate | conversion | video | gif |

`analyze` is also defined as a capability, but no operation uses it yet.

**Why separate them.** "Transformative" and "combinatory" describe engine
behaviour and mean little to a developer choosing a feature. Capabilities give
the docs and any future SDK a natural grouping (`flume.transform.trim`,
`flume.extract.audio`) without touching the engine. New kinds of work, such as
transcription, get a home without becoming one long flat list. End users see
neither: the consumer UI stays task-based ("Trim video", "Make a GIF").

**What the categories mean:**

- **Transformative:** one input, one output, same media type.
- **Combinatory:** several inputs, carried in the params, merged into one output.
- **Conversion:** the media type changes. The pipeline does not end here, the new
  type simply flows to the next step.

Categories are descriptive. Validation never reads them; it compares types.

## Operation registry

`backend/src/utils/registry.py` is the single source of truth for operations.
Each entry holds a name, category, capability, input types, output types and
param definitions.

| Param type | Notes |
|------------|-------|
| `string`, `boolean`, `url` | Checked for type only; `url` is checked as a string |
| `enum` | Must be one of `values` |
| `integer`, `float` | Checked against `min` / `max` |
| `timecode` | A string: `MM:SS`, `HH:MM:SS`, milliseconds, or bare seconds. Stored as a float. |
| `array` | `min_items` / `max_items`, and each item is validated |
| `object` | Nested `params`, validated recursively |

**Why a Python dictionary and not a database table:**

- An operation cannot exist in the registry without the code that runs it being
  deployed alongside it.
- It is versioned with the application.
- Lookups are in memory, with no query and no cache to manage.

## Intake: five validation gates

All checks run at submission, in `backend/src/service/validation.py`. The first
failure rejects the request with a message naming the operation and its position.

| Gate | Checks | Where |
|------|--------|-------|
| 1. Schema | Body is well formed, source is an HTTP(S) URL or `uploads/` path | Pydantic, `CreateJobRequest` |
| 2. Registry | Every operation exists | `validate_registry()` |
| 3. Params | Required, types, allowed values, bounds, no unknown params | `validate_params()` |
| 4. Type compatibility | Each step accepts what the previous one produces | `validate_type_compatibility()` |
| 5. Spec | Builds the enriched spec stored on the job | `build_pipeline_spec()` |

An empty pipeline is valid: the job is then a plain download. `join` takes its
inputs from `clips`, so it must not have a `source.uri` when it comes first.

If the source is an upload, the route checks that it was confirmed and marks it
attached. It then adds an implicit `download` step at index 0, so every job starts
the same way.

### Why operation-level validation, not phases

The alternative was grouping operations into fixed phases (sourcing, cutting,
transformation, enrichment, export) and rejecting anything out of order.

- Phases reject `watermark` then `trim`, though nothing technical prevents it.
- Type matching asks one question at each boundary: *can the next step consume
  what this one produced?* That is the only constraint that matters.

So `trim → extract_audio → compress` is valid (video, audio, audio), while
`extract_audio → resize` is rejected because `resize` needs video.

### Why a linear pipeline, not a graph

Steps run in order with no branches. A graph would allow conditional paths, but a
linear list is simpler to validate, store and explain, and covers current needs.
The cost is that the whole flow must be known up front.

The compiler analogy is useful here: the request is source code, the gates are
semantic analysis, and the pipeline spec is the intermediate representation that
workers execute. Catch type errors in the spec, before any compute runs.

## Execution

```mermaid
flowchart TD
  A["POST /v1/job"] --> B["Validate and save job<br/>status: pending"]
  B -->|orchestrator_queue| C["Orchestrator<br/>read metadata, check platform"]
  C -->|playlist| D["Create one child job per entry"]
  C -->|single| E["Create job steps"]
  D --> E
  E -->|download_queue| F["Step 0: download into workspace"]
  F -->|media_queue| G["Run next step with FFmpeg"]
  G -->|more steps| G
  G -->|last step| H["Upload final file to R2<br/>delete workspace"]
  F -->|no operations| H
  H --> I["status: succeeded"]
  C -. error .-> X["status: failed"]
  F -. error .-> X
  G -. error .-> X
```

| Stage | Code | Queue |
|-------|------|-------|
| Orchestrate | `celery_app/orchestrator.py` | `orchestrator_queue` |
| Download | `celery_app/download.py` | `download_queue` |
| Run operations | `celery_app/operations.py` | `media_queue` |
| Send webhooks | `celery_app/webhook.py` | `webhook_queue` |
| Clean up workspaces | `celery_app/cleanup.py` | `default_queue`, every 20 minutes |

**Files between steps stay on local disk.** Each job has a workspace directory
shared by the worker tasks, and each step reads the file named in the previous
step's `output_artifact`. Only the final file is uploaded to R2. The workspace is
deleted after the upload, and the cleanup task removes ones left behind.

**Playlists** fan out into child jobs with their own lifecycles. When all of them
finish, the parent becomes `succeeded`, `partial_success`, `failed` or
`cancelled`. A post holding several media at one URL, such as an X quote post, is
treated as a single job: see
[postmortem 001](../postmortem/001-x-quote-post-duplicate-jobs.md).

## Job status

| Status | Meaning |
|--------|---------|
| `pending` | Saved and queued |
| `processing` | A worker has started |
| `succeeded` | Every step finished |
| `partial_success` | Some playlist entries succeeded |
| `failed` | A step failed. The user can retry. |
| `dead` | Retried up to `max_retries` (default 3) |
| `cancelled` | Stopped by the user |

**Failure.** Steps depend on each other, so a failed step fails the job and later
steps do not run. FFmpeg errors are summarised in plain English by an LLM, with a
rule-based fallback. Retrying is a user action: it deletes the old steps and runs
the job again from the download.

**Cancellation.** A Redis flag aborts a running download, and workers re-check the
job before and after each step. A cancelled job never reports success.

## Events and delivery

Each lifecycle change emits an event (`job.created`, `step.completed`,
`job.failed` and so on). Matching webhook subscriptions get a signed POST, tried
up to 5 times with waits of 10 seconds, 1 minute, 10 minutes and 1 hour. Webhooks
belong to an API key, so jobs without one send none.

The finished file is fetched from `/v1/job/{id}/download`, which redirects to a
short-lived R2 URL.

Every job gets this link. `generate_download_link` is the only output type; add
another only together with the worker code that delivers it.

## Known gaps

- `subtitle` with `auto: true` fails, because transcription is not built.
- A nested object's missing required field is not caught at submission.
